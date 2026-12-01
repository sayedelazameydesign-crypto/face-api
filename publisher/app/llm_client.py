"""عميل توليد المحتوى (متوافق مع OpenAI-compatible / Manus).

إن لم يُضبط مفتاح/رابط LLM، يعمل في وضع محاكاة آمن يُرجع قالباً حتمياً دون
أي اتصال شبكي، مما يبقي دورة النشر قابلة للتشغيل في الاختبارات ووضع DRY_RUN،
ويعود إليه تلقائياً عند فشل أي استدعاء شبكي.
"""
from __future__ import annotations

import httpx

from app.config import settings
from app.skills import Skill


def _template_fallback(skill: Skill, product: dict) -> str:
    title = (product.get("product_title") or "منتجنا").strip()
    desc = (product.get("description") or "").strip()
    price = product.get("price")
    lines = [f"✨ {title}", ""]
    if desc:
        lines.append(desc)
        lines.append("")
    lines.append("اطلب الآن عبر واتساب أو زر رابط المتجر 👇")
    if price:
        lines.append(f"السعر: {price}")
    return "\n".join(lines)


async def _call_llm(system: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            settings.llm_api_url,
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.llm_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.7,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()


_USER_TEMPLATE = (
    "أنشئ منشوراً لمنتج متجر طباعة وتصميم عربي.\n"
    "المنتج: {title}\nالوصف: {description}\nالسعر: {price}\n"
    "رابط المتجر (يُضاف تلقائياً، لا تكتبه): {url}\n"
    "أعد نص المنشور فقط دون أي مقدمة أو شرح."
)


async def generate_post_text(skill: Skill, product: dict) -> str:
    """يولّد نص المنشور بناءً على المهارة. يعود للقالب الآمن إن تعذّر الـLLM."""
    system = skill.build_system_prompt()
    user = _USER_TEMPLATE.format(
        title=product.get("product_title", ""),
        description=product.get("description", ""),
        price=product.get("price") or "—",
        url=product.get("store_url", ""),
    )
    if not settings.llm_api_key.strip() or not settings.llm_api_url.strip():
        return _template_fallback(skill, product)
    try:
        return await _call_llm(system, user)
    except Exception:
        # رجوع آمن عند فشل الشبكة/المفتاح دون كسر الدورة
        return _template_fallback(skill, product)
