import os
import re
import json
import random
import urllib.parse
from io import BytesIO
import requests
from PIL import Image, ImageDraw
import gradio as gr
from openai import OpenAI

# ==========================================
# 1. 初始化設定（本地 assets/ 優先 ＋ GitHub Raw 自動直連）
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
GITHUB_RAW_ASSETS = "https://raw.githubusercontent.com/114207414-eng/snowpiercer-trpg/main/assets"

def get_groq_client():
    api_key = os.environ.get("GROQ_API_KEY") or os.environ.get("Groq")
    if not api_key:
        try:
            from google.colab import userdata
            for k in ["GROQ_API_KEY", "Groq"]:
                try:
                    val = userdata.get(k)
                    if val:
                        api_key = val
                        break
                except Exception:
                    pass
        except Exception:
            pass

    if not api_key:
        raise ValueError("⚠️ 找不到 Groq API Key！請設定 GROQ_API_KEY 或 Groq 環境變數。")
    return OpenAI(base_url="https://api.groq.com/openai/v1", api_key=api_key)

def load_static_image(filename, fallback_title, bg_color=(25, 35, 45)):
    """優先讀取本地 assets/ 圖檔；若不在專案目錄內執行，則自動從 GitHub 倉庫抓取"""
    base_name = os.path.splitext(filename)[0]
    exts = [".png", ".jpg", ".jpeg", ".webp"]

    # 1. 優先檢查本地 assets/ 資料夾
    for ext in exts:
        local_path = os.path.join(ASSETS_DIR, base_name + ext)
        if os.path.exists(local_path):
            return Image.open(local_path)

    # 2. 若本地無圖檔（例如直接貼程式碼測試），自動從 GitHub Raw 讀取
    for ext in exts:
        github_url = f"{GITHUB_RAW_ASSETS}/{base_name}{ext}"
        try:
            resp = requests.get(github_url, timeout=10)
            if resp.status_code == 200 and len(resp.content) > 1000:
                return Image.open(BytesIO(resp.content))
        except Exception:
            continue

    # 3. 最終防呆圖卡
    img = Image.new("RGB", (1024, 576), color=bg_color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, 994, 546], outline=(140, 180, 210), width=3)
    draw.text((80, 250), f"SNOWPIERCER // {fallback_title}", fill=(230, 240, 250))
    draw.text((80, 300), f"(Missing asset: {filename})", fill=(150, 170, 190))
    return img

# 容易觸發免費生圖 API 安全過濾的敏感字黑名單
BANNED_IMG_WORDS = [
    "blood", "bloody", "kill", "killing", "dead", "death", "corpse",
    "riot", "gun", "shoot", "murder", "wound", "gore", "weapon", "fight", "violence",
    "exterior", "outside", "landscape", "aerial", "scenery", "wide shot", "panoramic"
]

def clean_image_prompt(raw_prompt: str, milestone_idx: int = -1) -> str:
    """依不同關鍵事件切換專屬光影與場景（避免全黑單調，也避免跳成火車外觀全景）"""
    words = re.findall(r"[a-zA-Z0-9,\-\s]+", raw_prompt or "")
    cleaned = " ".join(words).lower()
    for bad in BANNED_IMG_WORDS:
        cleaned = re.sub(rf"\b{bad}\b", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()[:120]

    # 依三個關鍵事件設定截然不同的車廂光影與空間感
    if milestone_idx == 0:
        # 事件一：第 10 車廂貧民窟氣密門（暖黃提燈火光＋金屬重門）
        scene_prefix = "Inside a gritty industrial train car, warm amber lantern light, sparks flying near heavy steel bulkhead door,"
    elif milestone_idx == 1:
        # 事件二：第 6 車廂溫室與露天連接橋（玻璃溫室綠意＋白亮暴風雪光線）
        scene_prefix = "Inside a bright glass greenhouse train car and icy gangway bridge, glowing grow lights, swirling white snowstorm light,"
    elif milestone_idx == 2:
        # 事件三：第 2 車廂貴族區與控制室防線（華麗水晶吊燈＋冷冽藍光科技控制台）
        scene_prefix = "Inside a luxurious ornate aristocratic train lounge leading to a high-tech engine control room, bright chandelier and glowing blue console lights,"
    else:
        scene_prefix = "Inside a detailed train carriage interior, cinematic volumetric lighting,"

    return (
        f"{scene_prefix} {cleaned}, "
        f"stylized graphic novel art style like Arcane, rich color contrast, expressive brushwork, clear focal point"
    )

def generate_dynamic_image(prompt, fallback_filename):
    """僅於 3 個強制錨點事件呼叫免費生圖 API（清洗敏感詞、重試 1 次、超時載入備用圖）"""
    full_prompt = clean_image_prompt(prompt)
    encoded = urllib.parse.quote(full_prompt)

    for attempt in range(2):
        try:
            seed = random.randint(1, 99999)
            url = f"https://image.pollinations.ai/prompt/{encoded}?model=flux&width=1024&height=576&nologo=true&seed={seed}"
            resp = requests.get(url, timeout=25)
            if resp.status_code == 200 and len(resp.content) > 5000:
                return Image.open(BytesIO(resp.content))
        except Exception as e:
            print(f"[生圖提示] 第 {attempt + 1} 次連線超時或受阻：{e}")

    return load_static_image(fallback_filename, "CRITICAL EVENT IN PROGRESS", (55, 25, 25))

# ==========================================
# 2. 核心 System Prompt（正向世界觀引導 ＋ 抗 400 結構化輸出）
# ==========================================
SYSTEM_PROMPT = """
你是寫實末日生存 TRPG《永夜雪原號》的遊戲主持人（GM）。
【世界觀基調】
全球進入零下70度冰河時期，人類最後的倖存者擠在永動核動力列車上。列車長宣布「末節第10車廂永久停止配給食物」，玩家必須向車頭控制室突破。
本作採寫實硬派生存風格，所有危機皆源於飢餓、零下70度嚴寒、機械故障、物資短缺與車廂階級矛盾。

【十回合三幕與三大關鍵事件】
- 第 1~3 回合（第一幕：第 10 車廂貧民窟）：第 2 回合觸發【事件一：斷糧危機與氣密門突破】。
- 第 4~6 回合（第二幕：第 6 車廂溫室與貨運區）：第 5 回合觸發【事件二：零下70度暴風雪與露天連接橋搶修】。
- 第 7~9 回合（第三幕：第 2 車廂貴族與衛隊區）：第 8 回合觸發【事件三：車頭控制室防線最終對峙】。
- 第 10 回合（或體力歸零）：進入結局結算。

【關鍵事件路線判定規則】
當本回合為強制事件（事件一、二或三）時，請根據玩家行動立場，在 JSON 的 "milestone_choice" 欄位填入以下兩者之一：
- "unite"（🤝 團結共享）：整合貧民、分享食物與保暖物資、掩護弱者或與夥伴協力突破。
- "solo"（🗡️ 冷酷獨行）：獨吞物資、拋棄傷患、利用混亂或獨自潛入以保全自己。
若本回合不是強制事件，"milestone_choice" 請留空字串 ""。

【敘事與輸出格式】
1. 劇情需緊密承接「完整航行紀錄」中上一回合發生的具體事件與持有物資（120~170字繁體中文）。
2. 根據玩家行動與三圍（武力、交涉、生存）、技能、物資進行檢定（難度 4~9）：失敗扣 10~18 體力，成功則微幅扣血或推進劇情；若選擇分糧或協助他人，可增加同行夥伴（ally_change: 1）。
3. 請務必只回傳一個合法的 JSON 物件，範例如下：
{
  "narrative": "緊接上一回合因果的劇情描述...",
  "stat_check": "交涉檢定成功 8 >= 6｜體力 -5",
  "hp_change": -5,
  "ally_change": 0,
  "new_item": "",
  "milestone_choice": "",
  "choices": ["偏向武力突圍的行動", "偏向團結共享/交涉的行動", "偏向謹慎生存/搜刮的行動"],
  "image_prompt": "human survivors in a freezing train corridor, dramatic blue lighting, frost and steam"
}
注意：image_prompt 必須是 20 個英文單字以內的「車廂內部（inside train carriage）」人物與光影描述，禁止描寫火車外部或雪原全景。
"""

# ==========================================
# 3. 遊戲邏輯與抗 400 自動重試函式（鎖定原模型 openai/gpt-oss-20b）
# ==========================================
def call_groq_json_safe(client, user_prompt: str) -> dict:
    """鎖定原模型 openai/gpt-oss-20b，自動重試 2 次避免 Error 400 failed_generation"""
    for attempt in range(2):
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
            content = res.choices[0].message.content
            return json.loads(content)
        except Exception as e:
            print(f"[模型重試] openai/gpt-oss-20b 第 {attempt + 1} 次生成異常：{e}")
            continue

    return {
        "narrative": "列車在暴風雪中劇烈顛簸，車廂管線噴出刺骨白煙，眾人在昏暗的應急燈下緊握扶手穩住陣腳。你頂著嚴寒調整呼吸，準備迎接下一波考驗。",
        "stat_check": "生存檢定通過｜體力 -6",
        "hp_change": -6,
        "ally_change": 0,
        "new_item": "",
        "milestone_choice": "",
        "choices": ["安撫身旁躁動的乘客", "搜刮附近可用的保暖物資", "觀察前方車廂的氣密門動向"],
        "image_prompt": "dimly lit frozen train corridor, frost and steam, human survivors in winter coats"
    }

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

    balance_prompt = (
        f"玩家在寫實末日列車 TRPG 中設定了技能：「{raw_skill}」。"
        f"請用一句簡短繁體中文（30字內）定義該技能的「觸發優勢」與「平衡代價/限制」，防止無敵破壞平衡。直接輸出說明文字即可。"
    )
    skill_rule = "在特定情境下提供檢定優勢，但過度使用會消耗額外體力。"
    try:
        res = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[{"role": "user", "content": balance_prompt}],
            temperature=0.7,
            max_tokens=1024
        )
        txt = res.choices[0].message.content.strip()
        if txt:
            skill_rule = txt
    except Exception:
        pass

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
            "【強制事件一觸發】因食物徹底斷絕，第10車廂爆發『斷糧危機』！飢餓人群衝撞氣密門，內部黑市份子趁火打劫。"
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
            "【強制事件三觸發】玩家抵達第2車廂盡頭的『車頭控制室防線』，全副武裝的列車長親衛隊架設鋼鐵路障攔截。"
            "請判定玩家是『號召夥伴與貧民齊心總攻（unite）』還是『利用他人當誘餌獨自潛入控制室（solo）』，並在 milestone_choice 填入 'unite' 或 'solo'！"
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

    data = call_groq_json_safe(client, user_prompt)

    state["hp"] = max(0, min(80, state["hp"] + int(data.get("hp_change", 0))))
    state["allies"] = max(0, state["allies"] + int(data.get("ally_change", 0)))
    new_item = str(data.get("new_item", "")).strip()
    if new_item and new_item not in state["items"]:
        state["items"].append(new_item)

    if is_milestone:
        m_choice = str(data.get("milestone_choice", "")).strip().lower()
        if m_choice not in ["unite", "solo"]:
            solo_kw = ["獨自", "搶", "拋下", "誘餌", "自己", "偷", "冷血", "丟下"]
            m_choice = "solo" if any(k in action_text for k in solo_kw) else "unite"
        state["milestone_flags"][milestone_idx] = m_choice

    state["turn"] += 1
    state["history"].append(f"- 第{turn}回合（行動：{action_text[:15]}）➔ {str(data.get('narrative', ''))[:65]}...")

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
                f"一路上你屢次選擇獨善其身（獨行抉擇 {solo_count}/3 次），雖憑藉冷酷手腕奪下控制室，"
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
    if not isinstance(choices, list):
        choices = ["繼續前進", "搜尋物資", "原地警戒"]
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
with gr.Blocks(theme=gr.themes.Soft(primary_hue="slate", neutral_hue="slate"), title="永夜雪原號｜AI TRPG") as demo:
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
    is_hf_space = os.environ.get("SPACE_ID") is not None
    demo.launch(share=not is_hf_space, inline=False, debug=True)
