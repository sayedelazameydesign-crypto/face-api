import { afterEach, describe, expect, it, vi } from "vitest";
import {
  buildSkillSystemPrompt,
  invokeSkill,
  listSkills,
  loadSkill,
} from "./_core/llm";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("AI Skills Factory (SKILL.md) storefront integration", () => {
  it("lists repository skills from skills/", () => {
    const names = listSkills();
    expect(names).toEqual(
      expect.arrayContaining([
        "facebook-post-writer",
        "product-description-writer",
        "whatsapp-order-triage",
      ])
    );
  });

  it("loads product-description-writer and whatsapp-order-triage with full fields", () => {
    const descSkill = loadSkill("product-description-writer");
    expect(descSkill.name).toBe("product-description-writer");
    expect(descSkill.role.length).toBeGreaterThan(0);
    expect(descSkill.steps.length).toBeGreaterThanOrEqual(3);
    expect(descSkill.prohibitions.length).toBeGreaterThan(0);
    expect(descSkill.tests.length).toBeGreaterThan(0);
    expect(descSkill.body.length).toBeGreaterThan(0);

    const triageSkill = loadSkill("whatsapp-order-triage");
    expect(triageSkill.name).toBe("whatsapp-order-triage");
    expect(triageSkill.steps.length).toBeGreaterThanOrEqual(3);

    const prompt = buildSkillSystemPrompt(descSkill, "سياق إضافي للاختبار");
    expect(prompt).toContain("الدور:");
    expect(prompt).toContain("الخطوات المتسلسلة:");
    expect(prompt).toContain("الممنوعات:");
    expect(prompt).toContain("سياق إضافي للاختبار");
  });

  it("throws a clear error for an unknown skill", () => {
    expect(() => loadSkill("non-existent-skill-xyz")).toThrow("غير موجودة");
  });

  it("invokes LLM with the SKILL.md system prompt and user input", async () => {
    vi.stubEnv("MANUS_API_URL", "https://api.example");
    vi.stubEnv("MANUS_API_KEY", "test-skill-key");

    const request = vi.fn().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: "chatcmpl-1",
          created: 1700000000,
          model: "test-model",
          choices: [
            {
              index: 0,
              message: {
                role: "assistant",
                content: "وصف منتج تجريبي منضبط بمهارة المتجر",
              },
              finish_reason: "stop",
            },
          ],
        }),
        { status: 200, headers: { "content-type": "application/json" } }
      )
    );
    vi.stubGlobal("fetch", request);

    const output = await invokeSkill({
      skill: "product-description-writer",
      user: "كروت شخصية مطفية 350 جرام — 1000 كارت",
      extras: "لا تضف أسعاراً غير مذكورة",
    });

    expect(output).toBe("وصف منتج تجريبي منضبط بمهارة المتجر");
    expect(request).toHaveBeenCalledTimes(1);
    const [url, init] = request.mock.calls[0];
    expect(url).toBe("https://api.example/v1/chat/completions");
    const body = JSON.parse(String(init.body));
    expect(body.messages).toHaveLength(2);
    expect(body.messages[0].role).toBe("system");
    expect(body.messages[0].content).toContain("لا تضف أسعاراً غير مذكورة");
    expect(body.messages[1]).toEqual({
      role: "user",
      content: "كروت شخصية مطفية 350 جرام — 1000 كارت",
    });
  });
});
