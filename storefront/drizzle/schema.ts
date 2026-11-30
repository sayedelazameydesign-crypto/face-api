import { boolean, int, mysqlEnum, mysqlTable, text, timestamp, varchar } from "drizzle-orm/mysql-core";
export const users = mysqlTable("users", {
 id: int("id").autoincrement().primaryKey(), openId: varchar("openId", { length: 64 }).notNull().unique(), name: text("name"), email: varchar("email", { length: 320 }), loginMethod: varchar("loginMethod", { length: 64 }), role: mysqlEnum("role", ["user", "admin"]).default("user").notNull(), createdAt: timestamp("createdAt").defaultNow().notNull(), updatedAt: timestamp("updatedAt").defaultNow().onUpdateNow().notNull(), lastSignedIn: timestamp("lastSignedIn").defaultNow().notNull(),
});
export const printProducts = mysqlTable("print_products", {
 id: varchar("id", { length: 36 }).primaryKey(), slug: varchar("slug", { length: 180 }).notNull().unique(), title: varchar("title", { length: 220 }).notNull(), category: varchar("category", { length: 120 }).notNull(), price: int("price").notNull(), description: text("description").notNull(), formats: text("formats").notNull(), fileKey: varchar("fileKey", { length: 500 }).notNull(), fileName: varchar("fileName", { length: 255 }).notNull(), active: boolean("active").default(true).notNull(), createdAt: timestamp("createdAt").defaultNow().notNull(), updatedAt: timestamp("updatedAt").defaultNow().onUpdateNow().notNull(),
});
export type User = typeof users.$inferSelect;
export type InsertUser = typeof users.$inferInsert;
export type PrintProduct = typeof printProducts.$inferSelect;
