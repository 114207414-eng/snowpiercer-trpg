# 🚂 永夜雪原號（Snowpiercer AI TRPG）

基於大型語言模型與動態圖像生成的 10 回合末日生存文字冒險遊戲。

## 📖 故事背景
全球陷入零下 70 度的冰河時期，人類最後的倖存者擠在永不停歇的核動力列車上。列車長突然宣布「末節第 10 車廂永久停止配給食物」，玩家必須在 10 回合內帶領或獨自突破貧民窟、溫室貨運區與貴族防線，直達車頭控制室。

## ✨ 系統特色
- **動態敘事與自訂技能平衡**：支援預設與自訂技能，AI 自動生成限制條件維持遊戲平衡。
- **三幕十回合狀態機**：結合完整航行記憶摘要，確保每回合劇情緊密連貫。
- **關鍵抉擇與多重結局**：第 3、6、9 回合觸發強制危機事件，玩家的道德選擇（團結共享 vs. 冷酷獨行）與體力狀態將導向三種不同結局。
- **混合式美術管線**：固定事件底圖搭配關鍵事件動態算圖（Flux 模型），維持暗黑圖像小說視覺風格。

## 🚀 快速啟動（Google Colab）
1. 在 Colab 左側「鑰匙 (Secrets)」新增 `GROQ_API_KEY`（填入您的 Groq API Key）並開啟筆記本存取權。
2. 執行以下指令載入並啟動：
```python
import os
from google.colab import userdata

# 雙重相容讀取 Colab Secrets 中的 Groq 金鑰（支援 GROQ_API_KEY 或 Groq）
for key_name in ["GROQ_API_KEY", "Groq"]:
    try:
        val = userdata.get(key_name)
        if val:
            os.environ["GROQ_API_KEY"] = val
            break
    except Exception:
        pass

!git clone [https://github.com/114207414-eng/snowpiercer-trpg.git](https://github.com/114207414-eng/snowpiercer-trpg.git)
%cd snowpiercer-trpg
!pip install -q -r requirements.txt
!python app.py
