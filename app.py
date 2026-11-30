import os
import json
import random
import urllib.parse
from io import BytesIO
import requests
from PIL import Image, ImageDraw
import gradio as gr
from openai import OpenAI

# ==========================================
# 1. 圖片資源路徑與 API 初始化設定
# ==========================================
ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

def get_groq_client():
    api_key = os.environ.get("GROQ_API_KEY") or os.environ.get("Groq")
    if not api_key:
        try:
            from google.colab import userdata
            api_key = userdata.get("Groq") or userdata.get("GROQ_API_KEY")
        except Exception:
            pass

    if not api_key:
        raise ValueError("⚠️ 找不到 Groq API Key！請設定環境變數 GROQ_API_KEY（或於 Colab Secrets 設定 Groq）。")
    return OpenAI(base_url="https://api.groq.com/openai/v1", api_key=api_key)

def load_static_image(filename, fallback_title, bg_color=(25, 35, 45)):
    """從專案 assets 資料夾讀取固定圖檔（自動相容 png/jpg/webp）"""
    base_name = os.path.splitext(filename)[0]
    for ext in [".png", ".jpg", ".jpeg", ".webp"]:
        path = os.path.join(ASSETS_DIR, base_name + ext)
        if os.path.exists(path):
            return Image.open(path)

    img = Image.new("RGB", (1024, 576), color=bg_color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, 994, 546], outline=(140, 180, 210), width=3)
    draw.text((80, 250), f"SNOWPIERCER // {fallback_title}", fill=(230, 240, 250))
    draw.text((80, 300), f"(Not found in assets/: {filename})", fill=(150, 170, 190))
    return img

def generate_dynamic_image(prompt, fallback_filename):
    """僅於 3 個強制錨點事件呼叫免費生圖 API（指定 flux 模型對齊插畫質感，重試 1 次，超時載入備用圖）"""
    full_prompt = (
        f"A stylized digital game event illustration in the dark graphic novel style of Arcane and Frostpunk. "
        f"{prompt}. "
        f"Painterly brushstrokes, bold cel-shaded shadows, dramatic rim lighting, rich textures, no monsters, no text."
    )
    encoded = urllib.parse.quote(full_prompt)

    for attempt in range(2):
        try:
            seed = random.randint(1, 99999)
            url = f"https://image.pollinations.ai/prompt/{encoded}?model=flux&width=1024&height=576&nologo=true&seed={seed}"
            resp = requests.get(url, timeout=35)
            if resp.status_code == 200 and len(resp.content) > 1000:
                return Image.open(BytesIO(resp.content))
        except Exception as e:
            print(f"生圖第 {attempt + 1} 次連線逾時：{e}")

    return load_static_image(fallback_filename, "CRITICAL EVENT IN PROGRESS", (55, 25, 25))

# ==========================================
# 2. 核心 System Prompt（寫實生存 ＋ 三大關鍵事件路線判定）
# ==========================================
SYSTEM_PROMPT = """
你是寫實末日生存 TRPG《永夜雪原號》的遊戲主持人（GM）。
【世界觀核心】全球進入冰河時期，人類倖存者擠在永動核動力列車上。列車長宣布「末節第10車廂永久停止配給食物」，玩家為了活下去，必須向車頭控制室突破。
【重要禁令】本作為寫實人性與環境生存劇，嚴禁出現任何怪獸、喪屍、超自然或科幻異形生物！所有危機必須來自「飢餓、零下70度嚴寒、機械故障、物資分配內訌、派系背叛與武裝衛隊鎮壓」。

【十回合三幕與三大關鍵事件】
- 第 1~3 回合（第一幕：第 10 車廂貧民窟）：第 3 回合觸發【事件一：斷糧暴動與氣密門突破】。
- 第 4~6 回合（第二幕：第 6 車廂溫室與貨運區）：第 6 回合觸發【事件二：零下70度暴風雪與露天連接橋搶修】。
- 第 7~9 回合（第三幕：第 2 車廂貴族與衛隊區）：第 9 回合觸發【事件三：車頭控制室親衛隊最終防線】。
- 第 10 回合（或體力歸零）：進入結局結算。

【關鍵事件路線判定規則（極重要）】
當本回合為強制事件（事件一、二或三）時，請根據玩家行動的道德立場，在 JSON 的 "milestone_choice" 欄位嚴格填入以下兩者之一：
- "unite"（🤝 團結共享）：整合貧民、分享食物與保暖物資、掩護弱者或與夥伴正面協力突破（通常需承受較多體力風險，但能凝聚人心）。
- "solo"（🗡️ 冷酷獨行）：獨吞物資、拋棄傷患、利用混亂或把他人當誘餌以保全自己（通常較省體力，但失去人心）。
※ 若本回合不是強制事件，"milestone_choice" 請留空字串 ""。

【連貫性與輸出要求】
1. 劇情必須緊密承接「完整航行紀錄」中上一回合發生的具體事件、人物狀態與持有物資（130~180字繁體中文）。
2. 根據玩家行動與三圍（武力、交涉、生存）、技能、物資進行檢定（難度 4~9）：失敗應扣除 10~20 體力，成功則微幅扣血或推進劇情；若玩家選擇分糧/掩護弱者，可適當增加同行夥伴（ally_change: 1）。
3. 必須嚴格回傳合法 JSON，不得包含任何 Markdown 標記或額外文字：
{
  "narrative": "緊接上一回合因果的劇情描述...",
  "stat_check": "檢定結果摘要（例如：交涉檢定成功 8 >= 6｜體力 -5）",
  "hp_change": -5,
  "ally_change": 0,
  "new_item": "",
  "milestone_choice": "",
  "choices": ["偏向武力突圍的行動", "偏向團結共享/交涉的行動", "偏向謹慎生存/搜刮的行動"],
  "image_prompt": "Stylized game illustration of human survivors in a freezing post-apocalyptic train crisis, dramatic lighting, frost and sparks (no monsters, no text)"
}
"""

# ==========================================
# 3. 遊戲邏輯函式
# ==========================================
def roll_stats():
    return random.randint(3, 9), random.randint(3, 9), random.randint(3, 9)

def format_status(state):
    items_str = "、".join(state["items"]) if state["items"] else "無"

    def fmt_flag(val):
        if val == "unite":
            return "🤝團結"
        elif val == "solo":
            return "🗡️獨行"
        return "⏳未觸發"

    flags = state["milestone_flags"]
    flags_str = f"事件一【{fmt_flag(flags[0])}】｜事件二【{fmt_flag(flags[1])}】｜事件三【{fmt_flag(flags[2])}】"

    return (
        f"### 🪪 倖存者檔案：{state['name']}\n"
        f"- **專屬技能：** `{state['skill']}`（{state['skill_rule']}）\n"
        f"- **❤️ 生命體力：** `{state['hp']} / 80`\n"
        f"- **👥 同行夥伴：** `{state['allies']} 人`\n"
        f"- **⚖️ 關鍵抉擇：** {flags_str}\n"
        f"- **📊 基礎三圍：** ⚔️ 武力 `{state['force']}` ｜ 🗣️ 交涉 `{state['diplomacy']}` ｜ 🧭 生存 `{state['survival']}`\n"
        f"- **🎒 持有物資：** {items_str}"
    )

def start_game(name, force, diplomacy, survival, preset_skill, custom_skill):
    client = get_groq_client()
    player_name = name.strip() or "無名氏"
    raw_skill = custom_skill.strip()[:15] if custom_skill.strip() else preset_skill

    balance_prompt = f"""
    玩家在寫實末日列車 TRPG 中設定了技能：「{raw_skill}」。
    請用一句簡短繁體中文（30字內）定義該技能的「觸發優勢」與「平衡代價/限制」，防止無敵破壞平衡。
    直接輸出說明文字即可。
    """
    try:
        res = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[{"role": "user", "content": balance_prompt}],
            temperature=0.7,
            max_tokens=1024
        )
        skill_rule = res.choices[0].message.content.strip()
    except Exception:
        skill_rule = "在特定情境下提供檢定優勢，但過度使用會消耗額外體力。"

    state = {
        "name": player_name,
        "force": int(force),
        "diplomacy": int(diplomacy),
        "survival": int(survival),
        "skill": raw_skill,
        "skill_rule": skill_rule,
        "hp": 80,
        "allies": 0,
        "items": ["生鏽鐵管"],
        "turn": 1,
        "milestone_flags": ["", "", ""],
        "history": []
    }

    init_img = load_static_image("start.png", "ACT I - CAR 10 SLUMS", (30, 35, 45))
    intro_text = (
        f"刺耳的金屬摩擦聲在耳邊迴響，你睜開眼，發現自己身處《永夜雪原號》最末端的**第 10 車廂**。\n\n"
        f"車廂內擠滿了衣衫襤褸的貧民，昏暗的暖黃提燈在寒風中搖晃，結滿厚霜的車窗外是零下七十度的無盡暴風雪。"
        f"廣播傳來冰冷的機械音：『前方車廂配給正常，末節車廂今日起停止供餐。』絕望與躁動正在人群中蔓延，唯有向前奪下控制室才有一線生機……"
    )
    check_banner = f"> 🚂 **登車完成（第 1 / 10 回合）**｜專屬技能【{raw_skill}】：{skill_rule}"
    status_md = format_status(state)
    progress_md = "### 📍 當前位置：**第 10 車廂（貧民窟）** ➔ 第 6 車廂 ➔ 第 2 車廂 ➔ 車頭控制室"

    return (
        state,
        gr.update(visible=False),
        gr.update(visible=True),
        progress_md,
        init_img,
        f"{intro_text}\n\n---\n{check_banner}",
        status_md,
        gr.update(value="搜刮角落的廢棄物資箱", interactive=True),
        gr.update(value="向暴躁的人群喊話穩定軍心", interactive=True),
        gr.update(value="觀察通往前方車廂的氣密鐵門", interactive=True),
        gr.update(visible=True),
        gr.update(visible=False)
    )

def step_game(action_text, state):
    if not action_text or not action_text.strip():
        action_text = "謹慎觀察周遭環境並保持警戒"

    client = get_groq_client()
    turn = state["turn"]

    milestone_instruction = ""
    fallback_img_name = ""
    milestone_idx = -1

    if turn == 2:
        milestone_idx = 0
        fallback_img_name = "event1_riot.png"
        milestone_instruction = (
            "【強制事件一觸發】因食物徹底斷絕，第10車廂爆發『斷糧暴動』！飢餓人群衝撞氣密門，內部黑市份子趁火打劫。"
            "請在選項與劇情中呈現『整合群眾共同破門（unite）』與『趁亂獨吞物資強行突圍（solo）』的抉擇，並在 milestone_choice 填入 'unite' 或 'solo'！"
        )
    elif turn == 5:
        milestone_idx = 1
        fallback_img_name = "event2_bridge.png"
        milestone_instruction = (
            "【強制事件二觸發】玩家在通過第6與第2車廂之間的『露天連接橋』時，遭遇零下70度狂暴風雪與蒸氣管爆裂，同時隊伍內部因物資分配產生嚴重爭執。"
            "請判定玩家是『冒險搶修並平分物資（unite）』還是『保住自己物資拋下傷患（solo）』，並在 milestone_choice 填入 'unite' 或 'solo'！"
        )
    elif turn == 8:
        milestone_idx = 2
        fallback_img_name = "event3_guard.png"
        milestone_instruction = (
            "【強制事件三觸發】玩家抵達第2車廂盡頭的『車頭控制室防線』，全副武裝的列車長親衛隊架設鋼鐵路障開火攔截。"
            "請判定玩家是『號召夥伴與貧民齊心總攻（unite）』還是『利用他人當誘餌獨自潛入殺進控制室（solo）』，並在 milestone_choice 填入 'unite' 或 'solo'！"
        )

    is_milestone = (milestone_idx != -1)

    recent_summary = "\n".join(state["history"]) if state["history"] else "剛在第10車廂得知停止配給食物的消息"
    user_prompt = f"""
    【當前狀態】回合：{turn}/10｜姓名：{state['name']}｜體力：{state['hp']}/80｜同行人數：{state['allies']}
    三圍：武力{state['force']}、交涉{state['diplomacy']}、生存{state['survival']}
    技能：{state['skill']}（{state['skill_rule']}）｜持有物資：{state['items']}
    【完整航行紀錄（請務必承接此脈絡）】
    {recent_summary}
    【玩家本回合行動】{action_text}
    {milestone_instruction}
    """

    try:
        res = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.75,
            max_tokens=2048
        )
        data = json.loads(res.choices[0].message.content)
    except Exception as e:
        data = {
            "narrative": f"列車在暴風雪中劇烈顛簸，車廂內的飢餓與恐慌情緒持續發酵。你緊握著手中的工具，頂著寒氣向前推進。（系統重試提示：{e}）",
            "stat_check": "生存檢定通過｜體力 -8",
            "hp_change": -8,
            "ally_change": 0,
            "new_item": "",
            "milestone_choice": "unite" if is_milestone else "",
            "choices": ["安撫身旁躁動的乘客", "搜刮附近可用的保暖物資", "觀察前方車廂的守衛動向"],
            "image_prompt": "dimly lit stylized post-apocalyptic train corridor, frost and steam, human survivors"
        }

    state["hp"] = max(0, min(80, state["hp"] + int(data.get("hp_change", 0))))
    state["allies"] = max(0, state["allies"] + int(data.get("ally_change", 0)))
    new_item = data.get("new_item", "").strip()
    if new_item and new_item not in state["items"]:
        state["items"].append(new_item)

    if is_milestone:
        m_choice = data.get("milestone_choice", "").strip().lower()
        if m_choice not in ["unite", "solo"]:
            solo_kw = ["獨自", "搶", "拋下", "誘餌", "自己", "偷", "冷血", "丟下"]
            m_choice = "solo" if any(k in action_text for k in solo_kw) else "unite"
        state["milestone_flags"][milestone_idx] = m_choice

    state["turn"] += 1
    state["history"].append(f"- 第{turn}回合（行動：{action_text[:15]}）➔ {data.get('narrative', '')[:65]}...")

    curr_t = state["turn"]
    if curr_t <= 3:
        progress_md = f"### 📍 第 {curr_t} 回合｜**第 10 車廂（貧民窟）** ➔ 第 6 車廂 ➔ 第 2 車廂 ➔ 控制室"
    elif curr_t <= 6:
        progress_md = f"### 📍 第 {curr_t} 回合｜第 10 車廂 ➔ **第 6 車廂（溫室貨運區）** ➔ 第 2 車廂 ➔ 控制室"
    else:
        progress_md = f"### 📍 第 {curr_t} 回合｜第 10 車廂 ➔ 第 6 車廂 ➔ **第 2 車廂（貴族防線）** ➔ 控制室"

    if state["hp"] <= 0 or state["turn"] >= 10:
        unite_count = state["milestone_flags"].count("unite")
        solo_count = state["milestone_flags"].count("solo")

        if state["hp"] <= 0:
            end_title = "💀 【結局 C：永夜的雪原墓碑】"
            end_desc = "在無盡的嚴寒、飢餓與衝突中，你的體力徹底耗盡。列車在暴風雪中緩緩失去動力，最終化為冰原上一座沉默的鋼鐵墓碑。"
            end_img = load_static_image("end_c.png", "ENDING C - FROZEN TOMB", (20, 25, 35))
        elif unite_count >= 2:
            end_title = "🌅 【結局 A：新航線的黎明】"
            end_desc = (
                f"在關鍵時刻你選擇了與眾人並肩作戰（團結抉擇 {unite_count}/3 次）！你與倖存者們齊心奪下控制室，"
                f"廢除車廂階級並重啟全車糧食配給。雷達顯示前方冰原已開始融化，列車正駛向人類的新家園。"
            )
            end_img = load_static_image("end_a.png", "ENDING A - NEW HORIZON", (60, 50, 30))
        else:
            end_title = "👑 【結局 B：輪迴的冷血王座】"
            end_desc = (
                f"一路上你屢次選擇獨善其身（獨行抉擇 {solo_count}/3 次），雖憑藉冷酷手腕殺進控制室擊敗原列車長，"
                f"但看著眾叛親離的車廂與所剩無幾的能源數據，你沉默地坐上王座，成為新一代的冷血統治者。"
            )
            end_img = load_static_image("end_b.png", "ENDING B - COLD THRONE", (25, 35, 55))

        final_story = f"{data.get('narrative', '')}\n\n---\n### {end_title}\n{end_desc}"
        return (
            state,
            "### 🏁 旅程終點｜《永夜雪原號》航行日誌結算",
            end_img,
            final_story,
            format_status(state),
            gr.update(), gr.update(), gr.update(),
            gr.update(visible=False),
            gr.update(visible=True),
            f"## {end_title}\n{end_desc}"
        )

    img_output = generate_dynamic_image(data.get("image_prompt", ""), fallback_img_name) if is_milestone else gr.update()

    choices = data.get("choices", ["繼續前進", "搜尋物資", "原地警戒"])
    while len(choices) < 3:
        choices.append("謹慎前進")

    story_display = f"{data.get('narrative', '')}\n\n---\n> 🎲 **{data.get('stat_check', '檢定完成')}**"
    return (
        state,
        progress_md,
        img_output,
        story_display,
        format_status(state),
        gr.update(value=choices[0]),
        gr.update(value=choices[1]),
        gr.update(value=choices[2]),
        gr.update(visible=True),
        gr.update(visible=False),
        ""
    )

def reset_to_creation():
    return gr.update(visible=True), gr.update(visible=False)

# ==========================================
# 4. Gradio 雙階段單頁網頁介面
# ==========================================
with gr.Blocks(title="永夜雪原號｜AI TRPG") as demo:
    game_state = gr.State({})

    with gr.Column(visible=True) as creation_panel:
        gr.Markdown("# 🚂 末日列車求生：《永夜雪原號》")
        gr.Markdown("全球陷入冰河時期，倖存者擠在永不停歇的核動力列車上。你身處最底層的**第 10 車廂**，因食物停止配給，必須在 10 回合內突破重圍抵達車頭控制室。")
        banner_img = gr.Image(value=load_static_image("start.png", "SNOWPIERCER SURVIVAL"), label="列車檔案", interactive=False, height=300)

        with gr.Row():
            name_input = gr.Textbox(label="倖存者姓名", value="林默", placeholder="輸入你的名字...")
            roll_btn = gr.Button("🎲 隨機擲骰三圍 (3~9點)", variant="secondary")

        with gr.Row():
            f_init, d_init, s_init = roll_stats()
            force_num = gr.Number(label="⚔️ 武力 (近戰/破門)", value=f_init, interactive=False)
            diplomacy_num = gr.Number(label="🗣️ 交涉 (說服/招募)", value=d_init, interactive=False)
            survival_num = gr.Number(label="🧭 生存 (搜刮/抗寒)", value=s_init, interactive=False)

        with gr.Row():
            preset_radio = gr.Radio(
                choices=["近身格鬥精通", "老練機械師", "煽動人心", "極寒生存專家"],
                value="近身格鬥精通",
                label="選擇預設技能"
            )
            custom_skill_input = gr.Textbox(
                label="或自訂專屬技能（限 15 字內，優先採用；AI 將自動平衡）",
                max_lines=1,
                placeholder="例如：八極拳傳人、裝死大師..."
            )

        start_btn = gr.Button("🚂 登上末節車廂（開始遊戲）", variant="primary", size="lg")

    with gr.Column(visible=False) as game_panel:
        progress_header = gr.Markdown("### 📍 當前位置")
        with gr.Row():
            with gr.Column(scale=6):
                scene_image = gr.Image(label="當前場景視角（關鍵事件自動繪製）", type="pil", interactive=False, height=380)
                narrative_box = gr.Markdown("劇情載入中...")

            with gr.Column(scale=4):
                status_panel = gr.Markdown("狀態載入中...")
                gr.Markdown("---")

                with gr.Column(visible=True) as action_area:
                    gr.Markdown("### ⚡ 選擇你的行動（點擊即送出）")
                    choice_btn1 = gr.Button("行動 1", variant="secondary")
                    choice_btn2 = gr.Button("行動 2", variant="secondary")
                    choice_btn3 = gr.Button("行動 3", variant="secondary")
                    custom_action = gr.Textbox(label="或輸入自由行動指令", placeholder="例如：用鐵管撬開通風口...")
                    custom_submit = gr.Button("🚀 執行自訂行動", variant="primary")

                with gr.Column(visible=False) as ending_area:
                    ending_summary = gr.Markdown("")
                    restart_btn = gr.Button("🔄 重新開始新的一局", variant="primary", size="lg")

    roll_btn.click(fn=roll_stats, outputs=[force_num, diplomacy_num, survival_num])

    start_btn.click(
        fn=start_game,
        inputs=[name_input, force_num, diplomacy_num, survival_num, preset_radio, custom_skill_input],
        outputs=[
            game_state, creation_panel, game_panel, progress_header,
            scene_image, narrative_box, status_panel,
            choice_btn1, choice_btn2, choice_btn3, action_area, ending_area
        ]
    )

    step_outputs = [
        game_state, progress_header, scene_image, narrative_box, status_panel,
        choice_btn1, choice_btn2, choice_btn3, action_area, ending_area, ending_summary
    ]

    for btn in [choice_btn1, choice_btn2, choice_btn3]:
        btn.click(fn=step_game, inputs=[btn, game_state], outputs=step_outputs)

    custom_submit.click(fn=step_game, inputs=[custom_action, game_state], outputs=step_outputs).then(
        fn=lambda: "", outputs=custom_action
    )

    restart_btn.click(fn=reset_to_creation, outputs=[creation_panel, game_panel])

if __name__ == "__main__":
    demo.launch(
        theme=gr.themes.Soft(primary_hue="slate", neutral_hue="slate"),
        share=True
    )
