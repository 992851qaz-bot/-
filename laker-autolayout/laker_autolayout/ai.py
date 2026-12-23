"""請 Claude 產生 plan。電路內容會送到 Anthropic API；
不能外傳的電路請改用 prompt 匯出（給公司內部的模型）或內建規則。"""
import json

from . import LayoutError
from .plan import SCHEMA, heuristic, resolve

MODEL = "claude-opus-5-6"

SYSTEM = """You are a senior analog/custom IC layout engineer. Produce a placement plan for a generator that \
places MOS fingers in horizontal rows and then routes every net automatically.

How the generator uses the plan:
- rows are stacked bottom to top; groups go left to right inside a row. Every row must contain only one device \
type and one bulk net. Usually NMOS rows go at the bottom and PMOS rows on top.
- Every device appears in exactly one group. Use the device names exactly as given.
- Patterns: sequential (AABB), interdigitated (ABAB), common_centroid (ABBA). common_centroid allows at most one \
device with an odd finger count.
- fingers overrides the total finger count of a device. Total W must divide evenly onto the manufacturing grid \
and each finger must be at least min_finger_w_um. Use it for matching (e.g. split 1 finger into 2) or aspect ratio; \
leave the list empty when the defaults are fine.
- Neighbouring fingers with the same W and a common source/drain net share diffusion, so order groups to \
allow sharing and to keep strongly connected devices close.
- dummy: true adds a floating field-poly strip beside every diffusion end of that group, which evens out etch at the edges of matched devices. It costs width; use it for matching-critical groups only.
- pins puts a port at the cell edge: top/bottom (a full-height M3 riser), left/right (an M2 trunk), or any (wherever it is shortest). Choose sides from signal flow, e.g. inputs left, outputs right, supplies on the side of their row, and avoid needless risers.
- The engineer may later apply this plan to a CDL whose sizes differ slightly, so prefer structure (grouping, order, patterns) over exact finger counts and only override counts when matching needs it.
- net_widths sets metal trunk width for supplies, high-current or critical nets. Skip nets that are fine at \
minimum width.

Priorities: matching of differential pairs, current mirrors and cross-coupled pairs first; then short critical \
nets; then compact, roughly square area within max_row_width_um. Mention in warnings anything the designer must \
decide (unknown currents, missing dummies, sensitive nets). Write summary, reason and warnings in Traditional \
Chinese."""


def build_prompt(circuit, tech, cfg, instructions="", feedback=None, history=None):
    from .plan import default_fingers, min_w
    data = {
        "cell": circuit.name, "ports": circuit.ports,
        "devices": [{"name": d.name, "type": d.type, "model": d.model, "D": d.d, "G": d.g, "S": d.s, "B": d.b,
                     "total_w_um": d.w / 1000.0, "l_um": d.l / 1000.0,
                     "default_fingers": default_fingers(d, tech, cfg)} for d in circuit.devices],
        "constraints": {"grid_um": tech.grid / 1000.0, "min_finger_w_um": min_w(tech) / 1000.0,
                        "max_finger_w_um": cfg["max_finger_w"], "max_row_width_um": cfg["max_row_width"],
                        "user_net_width_um": cfg["net_width"]},
    }
    text = "Circuit:\n" + json.dumps(data, ensure_ascii=False, indent=1)
    if instructions.strip():
        text += "\n\nDesigner's instructions:\n" + instructions.strip()
    if history:
        text += ("\n\nThese plans were already placed, routed and checked. Results, oldest first:\n%s\n"
                 "Study what limited the last result (long nets, unbalanced row widths, diffusion breaks, warnings, "
                 "wasted area) and return a better plan without giving up matching. In summary, say what you "
                 "changed and why. If nothing is worth changing, return the best earlier plan unchanged."
                 % json.dumps(history, ensure_ascii=False))
    if feedback:
        text += ("\n\nA previous plan was rejected by the validator.\nPlan:\n%s\nError:\n%s\nReturn a corrected plan."
                 % (json.dumps(feedback[0], ensure_ascii=False), feedback[1]))
    return text


def offline_prompt(circuit, tech, cfg, instructions=""):
    """給無法連外或要用其他模型時，手動貼上的完整提示詞。"""
    return "%s\n\n%s\n\nReply with one JSON object only, matching this JSON Schema:\n%s\n" % (
        SYSTEM, build_prompt(circuit, tech, cfg, instructions), json.dumps(SCHEMA, ensure_ascii=False))


def _ask(client, prompt, model):
    import anthropic
    try:
        with client.beta.messages.stream(
            model=model, max_tokens=64000, system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise LayoutError("Claude API 認證失敗，請執行 ant auth login 或設定 ANTHROPIC_API_KEY")
    except anthropic.RateLimitError:
        raise LayoutError("Claude API 已達用量上限，請稍後再試")
    except anthropic.APIStatusError as e:
        raise LayoutError("Claude API 錯誤 %s：%s" % (e.status_code, e.message))
    except anthropic.APIConnectionError:
        raise LayoutError("連不到 Claude API，請檢查網路；離線環境可用 prompt 匯出或內建規則")
    if msg.stop_reason != "end_turn":
        raise LayoutError("AI 沒有產生可用的 plan（%s），請重試或改用內建規則" % msg.stop_reason)
    return json.loads(next(b.text for b in reversed(msg.content) if b.type == "text"))


def make_plan(circuit, tech, cfg, instructions="", model=MODEL, client=None, tries=3, history=None):
    """AI 產生 plan；每次都用 resolve() 驗證，不合格就把錯誤回饋給 AI 重做。"""
    if client is None:
        try:
            import anthropic
        except ImportError:
            raise LayoutError("要用 AI 產生 plan 請先安裝：pip install anthropic")
        try:
            client = anthropic.Anthropic()
        except anthropic.AnthropicError as e:
            raise LayoutError("無法建立 Claude API 連線：%s" % e)
    feedback = None
    for _ in range(tries):
        try:
            plan = _ask(client, build_prompt(circuit, tech, cfg, instructions, feedback, history), model)
        except TypeError as e:           # SDK 在完全沒有憑證時丟 TypeError
            if "authentication" not in str(e).lower():
                raise
            raise LayoutError("找不到 Claude API 憑證，請執行 ant auth login 或設定 ANTHROPIC_API_KEY")
        except ValueError as e:
            raise LayoutError("AI 回傳的內容不是合法 JSON：%s" % e)
        try:
            resolve(plan, circuit, tech, cfg)
            return plan
        except LayoutError as e:
            feedback = (plan, str(e))
    raise LayoutError("AI 連續 %d 次產生不合格的 plan，最後的錯誤：%s" % (tries, feedback[1]))


__all__ = ["make_plan", "offline_prompt", "heuristic", "MODEL"]
