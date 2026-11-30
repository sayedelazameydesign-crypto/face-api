import { createHash, createHmac, timingSafeEqual, randomUUID } from "node:crypto";
import { parse as parseCookie } from "cookie";
import { and, desc, eq } from "drizzle-orm";
import { z } from "zod";
import { TRPCError } from "@trpc/server";
import { printProducts } from "../drizzle/schema";
import { getDb } from "./db";
import { publicProcedure, router } from "./_core/trpc";
import { storageGetSignedUrl, storagePutPrivate } from "./storage";

const COOKIE = "elazamy_admin";
const PASS = () => process.env.STORE_ADMIN_PASSWORD ?? "";
const key = () => createHash("sha256").update(PASS()).digest();
const signature = (value: string) => createHmac("sha256", key()).update(value).digest("hex");
const validSession = (req: { headers: { cookie?: string } }) => {
 const token=parseCookie(req.headers.cookie ?? "")[COOKIE]; if(!token) return false;
 const [expires,sig]=token.split("."); if(!expires||!sig||Number(expires)<Date.now()) return false;
 const expected=Buffer.from(signature(expires),"hex"), actual=Buffer.from(sig,"hex");
 return actual.length===expected.length && timingSafeEqual(actual,expected);
};
const adminProcedure=publicProcedure.use(({ctx,next})=>{if(!validSession(ctx.req)) throw new TRPCError({code:"UNAUTHORIZED",message:"يلزم تسجيل دخول المدير"});return next();});
const formatRow=(p:any)=>({...p,formats:JSON.parse(p.formats),fileKey:undefined});
const loginAttempts=new Map<string,{count:number;until:number}>();
const safeSlug=(s:string)=>`${s.toLowerCase().replace(/[^a-z0-9\u0600-\u06ff]+/g,"-").replace(/^-|-$/g,"").slice(0,140)}-${randomUUID().slice(0,6)}`;
export const storeRouter=router({
 list:publicProcedure.query(async()=>{const db=await getDb();if(!db)return [];const rows=await db.select().from(printProducts).where(eq(printProducts.active,true)).orderBy(desc(printProducts.createdAt));return rows.map(formatRow);}),
 bySlug:publicProcedure.input(z.object({slug:z.string().max(180)})).query(async({input})=>{const db=await getDb();if(!db)return null;const [p]=await db.select().from(printProducts).where(and(eq(printProducts.slug,input.slug),eq(printProducts.active,true))).limit(1);return p?formatRow(p):null;}),
 admin:router({
  me:publicProcedure.query(({ctx})=>({authenticated:validSession(ctx.req)})),
  login:publicProcedure.input(z.object({password:z.string().min(1).max(256)})).mutation(({ctx,input})=>{const ip=String(ctx.req.ip||"unknown");const now=Date.now();const attempt=loginAttempts.get(ip);if(attempt&&attempt.until>now&&attempt.count>=8)throw new TRPCError({code:"TOO_MANY_REQUESTS",message:"محاولات كثيرة، حاول بعد دقائق."});const expected=PASS();if(!expected)throw new TRPCError({code:"INTERNAL_SERVER_ERROR",message:"لم تُضبط كلمة مرور الإدارة بعد."});const a=createHash("sha256").update(input.password).digest(),b=createHash("sha256").update(expected).digest();if(!timingSafeEqual(a,b)){loginAttempts.set(ip,{count:attempt&&attempt.until>now?attempt.count+1:1,until:now+10*60*1000});throw new TRPCError({code:"UNAUTHORIZED",message:"كلمة المرور غير صحيحة."});}loginAttempts.delete(ip);const exp=String(now+8*60*60*1000);ctx.res.cookie(COOKIE,`${exp}.${signature(exp)}`,{httpOnly:true,secure:true,sameSite:"none",path:"/",maxAge:8*60*60*1000});return {authenticated:true};}),
  logout:publicProcedure.mutation(({ctx})=>{ctx.res.clearCookie(COOKIE,{httpOnly:true,secure:true,sameSite:"none",path:"/"});return {ok:true};}),
  list:adminProcedure.query(async()=>{const db=await getDb();if(!db)throw new TRPCError({code:"INTERNAL_SERVER_ERROR",message:"قاعدة البيانات غير متاحة"});const rows=await db.select().from(printProducts).orderBy(desc(printProducts.createdAt));return rows.map(({fileKey,...p})=>({...p,formats:JSON.parse(p.formats)}));}),
  create:adminProcedure.input(z.object({title:z.string().min(2).max(220),category:z.string().min(1).max(120),price:z.number().int().min(0).max(100000000),description:z.string().max(5000),formats:z.array(z.enum(["AI","PSD","PDF","TIFF","PNG"])).min(1),fileName:z.string().max(255),fileBase64:z.string().max(28000000)})).mutation(async({input})=>{const ext=input.fileName.split(".").pop()?.toLowerCase();if(!["ai","psd","pdf","tif","tiff","png"].includes(ext||""))throw new TRPCError({code:"BAD_REQUEST",message:"صيغة الملف غير مدعومة"});const bytes=Buffer.from(input.fileBase64,"base64");if(bytes.length<1||bytes.length>20*1024*1024)throw new TRPCError({code:"PAYLOAD_TOO_LARGE",message:"الحد الأقصى للملف 20 ميجابايت"});const id=randomUUID();const stored=await storagePutPrivate(`designs/${id}/${input.fileName.replace(/[^a-zA-Z0-9._-]/g,"_")}`,bytes,"application/octet-stream");const db=await getDb();if(!db)throw new TRPCError({code:"INTERNAL_SERVER_ERROR",message:"قاعدة البيانات غير متاحة"});const slug=safeSlug(input.title);await db.insert(printProducts).values({id,slug,title:input.title,category:input.category,price:input.price,description:input.description,formats:JSON.stringify(input.formats),fileKey:stored.key,fileName:input.fileName,active:true});return {id,slug};}),
  update:adminProcedure.input(z.object({id:z.string().uuid(),title:z.string().min(2).max(220),category:z.string().min(1).max(120),price:z.number().int().min(0),description:z.string().max(5000),formats:z.array(z.enum(["AI","PSD","PDF","TIFF","PNG"])).min(1),active:z.boolean()})).mutation(async({input})=>{const db=await getDb();if(!db)throw new TRPCError({code:"INTERNAL_SERVER_ERROR",message:"قاعدة البيانات غير متاحة"});await db.update(printProducts).set({title:input.title,category:input.category,price:input.price,description:input.description,formats:JSON.stringify(input.formats),active:input.active}).where(eq(printProducts.id,input.id));return {ok:true};}),
  fileLink:adminProcedure.input(z.object({id:z.string().uuid()})).mutation(async({input})=>{const db=await getDb();if(!db)throw new TRPCError({code:"INTERNAL_SERVER_ERROR",message:"قاعدة البيانات غير متاحة"});const [p]=await db.select().from(printProducts).where(eq(printProducts.id,input.id)).limit(1);if(!p)throw new TRPCError({code:"NOT_FOUND"});const url=await storageGetSignedUrl(p.fileKey,300);return {url,fileName:p.fileName};})
 })
});
