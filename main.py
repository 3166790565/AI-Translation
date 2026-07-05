import logging
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext
import os
import sys
from tkinter import font as tkfont
import json
import re

APP_VERSION = "v2.3"

from app_settings import (
    AppSettings,
    SCREEN_TRANSLATE_FONT_OFFSET_MAX,
    SCREEN_TRANSLATE_FONT_OFFSET_MIN,
    load_settings,
    save_settings,
)
from hotkey_manager import GlobalHotkey, HotkeyError
from screen_translate import ScreenTranslator, enable_dpi_awareness

# 全局语言映射表，方便后续增加语言
LANGUAGE_MAP = {
    "自动检测": "[Detect language automatically]",
    "中文（简体）": "Chinese (Simplified)", 
    "中文（繁体）": "Chinese (Traditional)",
    "英文": "English",
    "日文": "Japanese",
    "日文（罗马音）": "日本语（罗马音）",
    "印尼语": "Indonesian",
    "西班牙语": "Spanish",
    "西班牙语（拉丁美洲）": "Spanish (Latin America)", 
    "法语": "French",
    "德语": "German",
    "意大利语": "Italian",
    "波兰语": "Polish",
    "俄语": "Russian",
    "阿拉伯语": "Arabic",
    "韩语": "Korean",
    "荷兰语": "Dutch",
    "荷兰语（比利时）": "Dutch (Belgium)",
    "荷兰语（荷兰）": "Dutch (Netherlands)",
    "葡萄牙语（巴西）": "Portuguese (Brazil)",
    "葡萄牙语（葡萄牙）": "Portuguese (Portugal)",
    "泰语": "Thai",
    "越南语": "Vietnamese",
    "祖鲁语": "Zulu",
    "乌克兰语": "Ukrainian",
    "乌尔都语": "Urdu",
    "乌兹别克语": "Uzbek",
    "乌兹别克语（拉丁）": "Uzbek (Latin)",
    "乌兹别克语（西里尔）": "Uzbek (Cyrillic)",
    "班图语": "Bantu",
    "土耳其语": "Turkish",
    "茨瓦纳语": "Tswana",
    "塔加路语": "Tagalog",
    "泰卢固语": "Telugu",
    "泰米尔语": "Tamil",
    "叙利亚语": "Syriac",
    "斯瓦希里语": "Swahili",
    "瑞典语": "Swedish", 
    "塞尔维亚语": "Serbian",
    "阿尔巴尼亚语": "Albanian",
    "斯洛文尼亚语": "Slovenian",
    "斯洛伐克语": "Slovak",
    "萨摩亚语": "Samoan",
    "梵语": "Sanskrit",
    "罗马尼亚语": "Romanian",
    "克丘亚语": "Quechua",
    "旁遮普语": "Punjabi",
    "北索托语": "Northern Sotho",
    "马耳他语": "Maltese",
    "马来语": "Malay",
    "蒙古语": "Mongolian",
    "马其顿语": "Macedonian",
    "毛利语": "Maori",
    "拉脱维亚语": "Latvian",
    "立陶宛语": "Lithuanian",
    "吉尔吉斯语": "Kyrgyz",
    "孔卡尼语": "Konkani",
    "卡纳达语": "Kannada",
    "哈萨克语": "Kazakh",
    "格鲁吉亚语": "Georgian",
    "希伯来语": "Hebrew",
    "希腊语": "Greek",
    "匈牙利语": "Hungarian",
    "芬兰语": "Finnish",
    "爱沙尼亚语": "Estonian",
    "克罗地亚语": "Croatian",
    "捷克语": "Czech",
    "保加利亚语": "Bulgarian",
    "白俄罗斯语": "Belarusian",
    "冰岛语": "Icelandic",
    "印地语": "Hindi",
    "高棉语": "Khmer",
    "老挝语": "Lao",
    "缅甸语": "Burmese",
    "尼泊尔语": "Nepali",
    "南非荷兰语": "Afrikaans",
    "阿姆哈拉语": "Amharic",
    "孟加拉语": "Bengali",
    "丹麦语": "Danish",
    "菲律宾语": "Filipino",
    "豪萨语": "Hausa",
    "伊博语": "Igbo",
    "爪哇语": "Javanese",
    "马拉地语": "Marathi",
    "挪威语": "Norwegian",
    "波斯语": "Persian",
    "约鲁巴语": "Yoruba"
}

def resource_path(relative_path):
    base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


_TRANSLATION_LABEL_RE = re.compile(
    r"^\s*(?:翻译|译文|结果|答案|输出|翻译结果|translation|translated text|answer|result|output|chinese|simplified chinese|chinese\s*\(simplified\)|中文|简体中文|中文（简体）)\s*[:：]\s*",
    re.IGNORECASE,
)


def build_translation_prompt(
    text,
    target_language="Chinese (Simplified)",
    source_language="[Detect language automatically]",
    target_language_display=None,
    source_language_display=None,
):
    target_name = target_language_display or target_language
    source_name = source_language_display or source_language
    return f"""你是一个严格的翻译引擎，只负责把输入文本翻译成指定目标语言。

目标语言：{target_name} / {target_language}
源语言：{source_name} / {source_language}

待翻译文本：
{text}

硬性规则：
1. 最终输出必须是目标语言，不要擅自改成英文或其他语言。
2. 如果输入已经是目标语言，只返回整理后的原文，不要翻译成其他语言。
3. 只输出译文本身，不要解释、不要 Markdown、不要引号。
4. 禁止输出“翻译：”“译文：”“Translation:”等任何标签或冒号前缀。
5. 保留数字、符号、专有名词和原文语气。"""


def clean_translation_result(text):
    result = str(text or "").strip()
    if result.startswith("```"):
        result = re.sub(r"^```\w*\s*", "", result)
        result = re.sub(r"\s*```$", "", result).strip()

    for _ in range(3):
        cleaned = _TRANSLATION_LABEL_RE.sub("", result).strip()
        if cleaned == result:
            break
        result = cleaned

    quote_pairs = {"\"": "\"", "'": "'", "“": "”", "‘": "’", "「": "」", "『": "』"}
    if len(result) >= 2 and quote_pairs.get(result[0]) == result[-1]:
        result = result[1:-1].strip()
    return result


def translate_text(
    text,
    model="gpt-4",
    target_language="Chinese (Simplified)",
    source_language="[Detect language automatically]",
    target_language_display=None,
    source_language_display=None,
):
    if "deepseek" in model:
        result, _sikao = deepseek(
            model,
            text,
            target_language,
            source_language,
            target_language_display=target_language_display,
            source_language_display=source_language_display,
        )
        return clean_translation_result(result)

    import requests
    
    url = "https://gateway.api.airapps.co/aa_service=server5/aa_apikey=5N3NR9SDGLS7VLUWSEN9J30P//v3/proxy/open-ai/v1/chat/completions"
    headers = {
        "Host": "gateway.api.airapps.co",
        "Content-Type": "application/json",
        "User-Agent": "iOS-TranslateNow/8.17.2.1001 CFNetwork/3826.500.111.2.2 Darwin/24.4.0",
        "Connection": "keep-alive",
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh-Hans;q=0.9",
        "Air-User-Id": "49CE3053-FC0C-4FB0-9F6F-141EF7CA5DE8"
    }
    prompt = build_translation_prompt(
        text,
        target_language=target_language,
        source_language=source_language,
        target_language_display=target_language_display,
        source_language_display=source_language_display,
    )
    data = {
        "model": model,
        "top_p": 0.3,
        "messages": [
            {
                "role": "user",
                "content": prompt,
            }
        ],
        "temperature": 0.1,
        "stream": False
    }

    try:
        res = requests.post(url, headers=headers, json=data, timeout=60)
        res.encoding = 'utf-8'
        result = res.json()
        return clean_translation_result(result['choices'][0]['message']['content'])
    except Exception as e:
        logging.warning(f'翻译失败: {str(e)}')
        return text

def deepseek(
    model,
    text,
    target_language="Chinese (Simplified)",
    source_language="[Detect language automatically]",
    target_language_display=None,
    source_language_display=None,
):
    import requests

    url = "https://openai-forward-api.topwidgets.cn/v1/chat/completions/stream"
    prompt = build_translation_prompt(
        text,
        target_language=target_language,
        source_language=source_language,
        target_language_display=target_language_display,
        source_language_display=source_language_display,
    )
    data = {
        'model': model,
        'messages': [
            {
                'role': 'user',
                'content': prompt,
            }
        ]
    }
    # 使用原始请求中的时间戳和签名
    headers = {
        'Content-Type': "application/json",
        'Origin': "tw://topseek",
        'X-Timestamp': "1745651431113",
        'User-Agent': "Mozilla/5.0 (iPhone; CPU iPhone OS 18_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
        'Host': "openai-forward-api.topwidgets.cn",
        'Connection': "keep-alive",
        'Sec-Fetch-Mode': "cors",
        'Accept-Language': "zh-CN,zh-Hans;q=0.9",
        'Sec-Fetch-Dest': "empty",
        'Accept': "*/*",
        'Sec-Fetch-Site': "cross-site",
        'X-Signature': "5b3c3207ad5c238351c29e3656b6a2685a7fc0736416a942cecc69fb1b031523",
        'X-Source': "ts",
        'X-Device-Id': "70cf1f9330054feabcf64c20006d3b09",
        'X-Session-Id': "41904a20-b05f-477c-b800-02967a0906a4",
        #'Accept-Encoding': 'gzip, deflate, br'

    }
    
    # 使用stream=True参数来启用流式传输
    response = requests.request("POST", url, json=data, headers=headers, stream=True, timeout=60)

    # 处理流式响应
    full_content = ""
    sikao_content = ""
    
    # 遍历响应的每一行
    for line in response.iter_lines():
        if not line:
            continue
        
        try:
            # 尝试解码为UTF-8
            line_text = line.decode('utf-8')
            # 检查是否是流式数据格式
            if "data:" in line_text:
                data_str = line_text[6:]

                
                # 检查是否是结束标记
                if data_str == "[DONE]":
                    break
                    
                # 尝试解析JSON数据
                try:
                    data = json.loads(data_str)
                    if 'messages' in data:
                        for message in data['messages']:
                            if 'content' in message:
                                content = message['content']
                                type = message['msg_type']
                                if type == 'normal':
                                    full_content += content
                                else:
                                    sikao_content += content
                                #print(content, end='', flush=True)  # 实时打印
                except json.JSONDecodeError:
                    pass  # 如果JSON解析失败，继续处理下一行
            else:
                # 如果不是以'data: '开头，直接打印原始行
                print(line_text)
        except Exception as e:
            print(f"Error decoding line: {e}")
            # 如果解码失败，继续处理下一行
            pass
    
    # 打印完整的响应内容
    #if full_content:
        #print(f"\n完整响应内容: {full_content}")
    
    return full_content, sikao_content

class CleanSelect(tk.Frame):
    def __init__(self, parent, variable, values, colors, font):
        super().__init__(
            parent,
            bg=colors["white"],
            highlightthickness=1,
            highlightbackground=colors["line"],
            highlightcolor=colors["accent"],
            takefocus=1,
        )
        self.variable = variable
        self.values = list(values)
        self.colors = colors
        self.font = font
        self.popup = None
        self.columnconfigure(0, weight=1)

        self.value_label = tk.Label(
            self,
            textvariable=variable,
            bg=colors["white"],
            fg=colors["ink"],
            font=font,
            anchor="w",
            padx=8,
            pady=6,
        )
        self.value_label.grid(row=0, column=0, sticky="ew")

        self.arrow_label = tk.Label(
            self,
            text="⌄",
            bg=colors["white"],
            fg=colors["accent"],
            font=("Microsoft YaHei UI", 11, "bold"),
            width=2,
        )
        self.arrow_label.grid(row=0, column=1, sticky="ns")

        for widget in (self, self.value_label, self.arrow_label):
            widget.bind("<Button-1>", self.open_popup)
        self.bind("<Return>", self.open_popup)
        self.bind("<space>", self.open_popup)
        self.bind("<Down>", self.open_popup)

    def open_popup(self, _event=None):
        if self.popup and self.popup.winfo_exists():
            self.close_popup()
            return "break"

        visible_rows = min(10, len(self.values))
        self.popup = tk.Toplevel(self)
        self.popup.overrideredirect(True)
        self.popup.configure(bg=self.colors["line"])
        self.popup.geometry(
            f"{self.winfo_width()}x{visible_rows * 24 + 2}+{self.winfo_rootx()}+{self.winfo_rooty() + self.winfo_height() + 2}"
        )

        listbox = tk.Listbox(
            self.popup,
            activestyle="none",
            bd=0,
            bg=self.colors["white"],
            exportselection=False,
            fg=self.colors["ink"],
            font=self.font,
            height=visible_rows,
            highlightbackground=self.colors["line"],
            highlightcolor=self.colors["accent"],
            highlightthickness=1,
            relief=tk.FLAT,
            selectbackground=self.colors["accent_soft"],
            selectforeground=self.colors["ink"],
        )
        listbox.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        for value in self.values:
            listbox.insert(tk.END, value)

        current_value = self.variable.get()
        if current_value in self.values:
            current_index = self.values.index(current_value)
            listbox.selection_set(current_index)
            listbox.see(current_index)
            listbox.activate(current_index)

        listbox.bind("<ButtonRelease-1>", lambda _event: self.choose_value(listbox))
        listbox.bind("<Return>", lambda _event: self.choose_value(listbox))
        listbox.bind("<Escape>", lambda _event: self.close_popup())
        listbox.bind("<MouseWheel>", lambda event: self.scroll_list(listbox, event))
        self.popup.bind("<FocusOut>", lambda _event: self.close_popup())
        self.popup.after_idle(listbox.focus_set)
        return "break"

    def choose_value(self, listbox):
        selection = listbox.curselection()
        if selection:
            self.variable.set(self.values[selection[0]])
        self.close_popup()
        return "break"

    def scroll_list(self, listbox, event):
        listbox.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def close_popup(self):
        if self.popup and self.popup.winfo_exists():
            self.popup.destroy()
        self.popup = None
        return "break"


class CleanNumberInput(tk.Frame):
    def __init__(self, parent, variable, min_value, max_value, colors, font, command=None):
        super().__init__(
            parent,
            bg=colors["white"],
            highlightthickness=1,
            highlightbackground=colors["line"],
            highlightcolor=colors["accent"],
            takefocus=0,
        )
        self.variable = variable
        self.min_value = min_value
        self.max_value = max_value
        self.colors = colors
        self.command = command
        self.columnconfigure(1, weight=1)

        self.minus_button = self._build_step_button("−", self.decrease)
        self.minus_button.grid(row=0, column=0, sticky="ns")

        self.entry = tk.Entry(
            self,
            bd=0,
            bg=colors["white"],
            fg=colors["ink"],
            font=font,
            insertbackground=colors["accent"],
            justify="center",
            relief=tk.FLAT,
            textvariable=variable,
            width=4,
        )
        self.entry.grid(row=0, column=1, sticky="ew", padx=(2, 2), ipady=6)
        self.entry.bind("<Return>", self.commit)
        self.entry.bind("<FocusOut>", self.commit)
        self.entry.bind("<Up>", self.increase)
        self.entry.bind("<Down>", self.decrease)

        self.plus_button = self._build_step_button("+", self.increase)
        self.plus_button.grid(row=0, column=2, sticky="ns")

    def _build_step_button(self, text, command):
        button = tk.Label(
            self,
            text=text,
            bg=self.colors["accent_soft"],
            fg=self.colors["accent"],
            font=("Microsoft YaHei UI", 10, "bold"),
            width=3,
            cursor="hand2",
        )
        button.bind("<Button-1>", command)
        button.bind("<Enter>", lambda event: event.widget.config(bg="#DBEAFE"))
        button.bind("<Leave>", lambda event: event.widget.config(bg=self.colors["accent_soft"]))
        return button

    def _read_value(self):
        try:
            return int(self.variable.get().strip())
        except ValueError:
            return 0

    def _write_value(self, value):
        value = max(self.min_value, min(self.max_value, value))
        self.variable.set(str(value))
        if self.command:
            self.command()

    def increase(self, _event=None):
        self._write_value(self._read_value() + 1)
        return "break"

    def decrease(self, _event=None):
        self._write_value(self._read_value() - 1)
        return "break"

    def commit(self, _event=None):
        if self.command:
            self.command()
        return "break"


class TranslatorApp:
    def __init__(self, root):
        # 应用主题
        self.root = root
        self.style = ttk.Style(root)
        available_themes = set(self.style.theme_names())
        self.style.theme_use("vista" if "vista" in available_themes else "clam")
        self.app_settings = load_settings()
        self.hotkey_manager = None
        self.screen_translator = None
        
        self._configure_window()
        self._configure_design_system()
        self._build_main_layout()

        self.screen_translator = ScreenTranslator(
            self.root,
            translate_text,
            self.get_screen_translate_context,
            self.set_status,
        )
        self.hotkey_manager = GlobalHotkey(
            callback=lambda: self.root.after(0, self.trigger_screen_translate),
            on_error=lambda message: self.root.after(0, self.handle_hotkey_error, message),
        )
        self.apply_screen_translate_settings(initial=True)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _configure_window(self):
        self.colors = {
            "shell": "#F6F8FC",
            "canvas": "#F6F8FC",
            "surface": "#FFFFFF",
            "surface_alt": "#F8FAFF",
            "accent_soft": "#EAF2FF",
            "teal_soft": "#ECFEFF",
            "ink": "#172033",
            "muted": "#6B7280",
            "line": "#D8E0EE",
            "accent": "#2563EB",
            "accent_dark": "#1D4ED8",
            "ok": "#14B8A6",
            "warn": "#D97706",
            "danger": "#DC2626",
            "white": "#FFFFFF",
        }
        self.bg_color1 = self.colors["canvas"]
        self.bg_color2 = self.colors["accent"]
        self.root.title(f"AI 翻译工作台 {APP_VERSION}")
        self.root.geometry("900x1000")
        self.root.minsize(980, 1000)
        self.root.configure(bg=self.colors["shell"])

        try:
            icon_path = resource_path("app_icon.ico")
            if os.path.exists(icon_path):
                self.root.iconbitmap(icon_path)
        except Exception as e:
            logging.warning(f"加载图标失败: {str(e)}")

    def _configure_design_system(self):
        available_themes = set(self.style.theme_names())
        if "clam" in available_themes:
            self.style.theme_use("clam")

        self.title_font = tkfont.Font(family="Bahnschrift SemiBold", size=26, weight="bold")
        self.section_font = tkfont.Font(family="Microsoft YaHei UI", size=12, weight="bold")
        self.normal_font = tkfont.Font(family="Microsoft YaHei UI", size=10)
        self.caption_font = tkfont.Font(family="Microsoft YaHei UI", size=9)
        self.button_font = tkfont.Font(family="Microsoft YaHei UI", size=10, weight="bold")
        self.editor_font = tkfont.Font(family="Microsoft YaHei UI", size=11)
        self.route_font = tkfont.Font(family="Consolas", size=10, weight="bold")

        self.style.configure("TFrame", background=self.colors["canvas"])
        self.style.configure("Shell.TFrame", background=self.colors["shell"])
        self.style.configure("Workbench.TFrame", background=self.colors["canvas"])
        self.style.configure("Hero.TFrame", background=self.colors["surface"])
        self.style.configure("Card.TFrame", background=self.colors["surface"])
        self.style.configure("Field.TFrame", background=self.colors["surface"])
        self.style.configure("Status.TFrame", background=self.colors["surface"])

        self.style.configure("TLabel", background=self.colors["canvas"], foreground=self.colors["ink"], font=self.normal_font)
        self.style.configure("HeroTitle.TLabel", background=self.colors["surface"], foreground=self.colors["ink"], font=self.title_font)
        self.style.configure("HeroSub.TLabel", background=self.colors["surface"], foreground=self.colors["muted"], font=self.normal_font)
        self.style.configure("HeroMeta.TLabel", background=self.colors["accent_soft"], foreground=self.colors["accent"], font=self.route_font)
        self.style.configure("FieldTitle.TLabel", background=self.colors["surface"], foreground=self.colors["ink"], font=self.section_font)
        self.style.configure("Caption.TLabel", background=self.colors["surface"], foreground=self.colors["muted"], font=self.caption_font)
        self.style.configure("CardHint.TLabel", background=self.colors["surface"], foreground=self.colors["muted"], font=self.caption_font)
        self.style.configure("StatusDot.TLabel", background=self.colors["surface"], foreground=self.colors["ok"], font=("Microsoft YaHei UI", 13, "bold"))
        self.style.configure("StatusText.TLabel", background=self.colors["surface"], foreground=self.colors["ink"], font=self.caption_font)
        self.style.configure("Title.TLabel", background=self.colors["surface"], foreground=self.colors["accent"], font=self.title_font)

        self.style.configure(
            "Card.TLabelframe",
            background=self.colors["surface"],
            bordercolor=self.colors["line"],
            relief="solid",
        )
        self.style.configure(
            "Card.TLabelframe.Label",
            background=self.colors["canvas"],
            foreground=self.colors["ink"],
            font=self.section_font,
        )
        self.style.configure(
            "Editor.TLabelframe",
            background=self.colors["surface"],
            bordercolor=self.colors["line"],
            relief="solid",
        )
        self.style.configure(
            "Editor.TLabelframe.Label",
            background=self.colors["canvas"],
            foreground=self.colors["ink"],
            font=self.section_font,
        )

        self.style.configure("TEntry", fieldbackground=self.colors["surface_alt"], foreground=self.colors["ink"], padding=5)
        self.style.configure("TCheckbutton", background=self.colors["surface"], foreground=self.colors["ink"], font=self.normal_font)

        self.style.configure("Accent.TButton", font=self.button_font, padding=(16, 10), background=self.colors["accent"], foreground=self.colors["white"])
        self.style.map(
            "Accent.TButton",
            foreground=[("disabled", "#D1D5DB"), ("!disabled", self.colors["white"])],
            background=[("pressed", self.colors["accent_dark"]), ("active", "#2563EB"), ("disabled", "#94A3B8"), ("!disabled", self.colors["accent"])],
        )
        self.style.configure("Secondary.TButton", font=self.button_font, padding=(14, 10), background=self.colors["surface_alt"], foreground=self.colors["ink"])
        self.style.map(
            "Secondary.TButton",
            background=[("pressed", "#DDE8F8"), ("active", self.colors["accent_soft"]), ("!disabled", self.colors["surface_alt"])],
            foreground=[("!disabled", self.colors["ink"])],
        )
        self.style.configure("Ghost.TButton", font=self.button_font, padding=(12, 10), background=self.colors["surface"], foreground=self.colors["muted"])

    def _build_main_layout(self):
        shell = ttk.Frame(self.root, style="Shell.TFrame", padding=(22, 22, 22, 20))
        shell.pack(fill=tk.BOTH, expand=True)

        main_frame = ttk.Frame(shell, style="Workbench.TFrame", padding=(24, 20, 24, 16))
        main_frame.pack(fill=tk.BOTH, expand=True)

        self._build_hero(main_frame)
        self._build_translation_controls(main_frame)
        self._build_screen_translate_panel(main_frame)
        self._build_editor_area(main_frame)
        self._build_action_bar(main_frame)
        self._build_status_bar(main_frame)

    def _build_hero(self, parent):
        hero = ttk.Frame(parent, style="Hero.TFrame", padding=(18, 14, 18, 16))
        hero.pack(fill=tk.X, pady=(0, 16))
        hero.columnconfigure(0, weight=1)

        stripe = tk.Canvas(hero, height=5, bg=self.colors["surface"], highlightthickness=0)
        stripe.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 14))

        def paint_stripe(_event=None):
            width = max(stripe.winfo_width(), 1)
            stripe.delete("stripe")
            stripe.create_rectangle(0, 0, int(width * 0.58), 5, fill=self.colors["accent"], outline="", tags="stripe")
            stripe.create_rectangle(int(width * 0.58), 0, int(width * 0.78), 5, fill=self.colors["ok"], outline="", tags="stripe")
            stripe.create_rectangle(int(width * 0.78), 0, width, 5, fill="#93C5FD", outline="", tags="stripe")

        stripe.bind("<Configure>", paint_stripe)

        ttk.Label(hero, text="AI 翻译工作台", style="HeroTitle.TLabel").grid(row=1, column=0, sticky="sw")
        ttk.Label(
            hero,
            text="文本翻译、截图取词、译文输出在同一条处理线上完成。",
            style="HeroSub.TLabel",
        ).grid(row=2, column=0, sticky="nw", pady=(6, 0))

        self.route_var = tk.StringVar(value="AUTO  →  中文（简体）")
        ttk.Label(hero, textvariable=self.route_var, style="HeroMeta.TLabel", padding=(10, 5)).grid(row=1, column=1, sticky="ne")
        ttk.Label(hero, text=f"{APP_VERSION} / desktop", style="HeroSub.TLabel").grid(row=2, column=1, sticky="se", pady=(6, 0))

    def _build_translation_controls(self, parent):
        control_frame = ttk.LabelFrame(parent, text="翻译路径", style="Card.TLabelframe", padding=(16, 12, 16, 14))
        control_frame.pack(fill=tk.X, pady=(0, 12))
        control_frame.columnconfigure((0, 1, 2), weight=1, uniform="translation_fields")

        self.model_var = tk.StringVar(value="gpt-4o")
        self.source_language_var = tk.StringVar(value="自动检测")
        self.language_var = tk.StringVar(value="中文（简体）")

        self.model_combo = self._build_labeled_combo(
            control_frame,
            0,
            "翻译模型",
            self.model_var,
            ("gpt-4", "gpt-4o", "gpt-4o-mini", "deepseek-r1", "deepseek-v3"),
            "决定速度、成本和表达稳定性",
            current_index=1,
        )
        self.source_language_combo = self._build_labeled_combo(
            control_frame,
            1,
            "源语言",
            self.source_language_var,
            tuple(LANGUAGE_MAP.keys()),
            "不确定时保持自动检测",
            current_index=0,
        )
        target_languages = [lang for lang in LANGUAGE_MAP.keys() if lang != "自动检测"]
        self.language_combo = self._build_labeled_combo(
            control_frame,
            2,
            "目标语言",
            self.language_var,
            tuple(target_languages),
            "译文最终输出语言",
            current_index=0,
        )

        self.source_language_var.trace_add("write", self.update_language_route)
        self.language_var.trace_add("write", self.update_language_route)
        self.update_language_route()

    def _build_labeled_combo(self, parent, column, label, variable, values, caption, current_index=0):
        field = ttk.Frame(parent, style="Field.TFrame", padding=(12, 10, 12, 10))
        field.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 10, 0 if column == 2 else 10))
        field.columnconfigure(0, weight=1)

        ttk.Label(field, text=label, style="FieldTitle.TLabel").grid(row=0, column=0, sticky="w")
        select = CleanSelect(field, variable, values, self.colors, self.normal_font)
        if values:
            variable.set(values[current_index])
        select.grid(row=1, column=0, sticky="ew", pady=(8, 6))
        ttk.Label(field, text=caption, style="Caption.TLabel").grid(row=2, column=0, sticky="w")
        return select

    def _build_screen_translate_panel(self, parent):
        screen_translate_frame = ttk.LabelFrame(parent, text="截图翻译浮层", style="Card.TLabelframe", padding=(16, 12, 16, 12))
        screen_translate_frame.pack(fill=tk.X, pady=(0, 12))
        screen_translate_frame.columnconfigure(2, weight=1)

        self.screen_translate_enabled_var = tk.BooleanVar(value=self.app_settings.screen_translate_enabled)
        self.screen_translate_hotkey_var = tk.StringVar(value=self.app_settings.screen_translate_hotkey)
        self.screen_translate_font_offset_var = tk.StringVar(value=str(self.app_settings.screen_translate_font_size_offset))

        self.screen_translate_check = ttk.Checkbutton(
            screen_translate_frame,
            text="启用屏幕取词",
            variable=self.screen_translate_enabled_var,
            command=self.on_screen_translate_setting_changed,
        )
        self.screen_translate_check.grid(row=0, column=0, padx=(0, 16), pady=(0, 8), sticky="w")

        ttk.Label(screen_translate_frame, text="快捷键", style="CardHint.TLabel").grid(row=0, column=1, padx=(0, 8), pady=(0, 8), sticky="e")
        self.screen_translate_hotkey_entry = ttk.Entry(
            screen_translate_frame,
            textvariable=self.screen_translate_hotkey_var,
            width=18,
            font=self.normal_font,
        )
        self.screen_translate_hotkey_entry.grid(row=0, column=2, padx=(0, 10), pady=(0, 8), sticky="ew")

        self.save_hotkey_button = ttk.Button(
            screen_translate_frame,
            text="保存设置",
            command=self.on_screen_translate_setting_changed,
            style="Secondary.TButton",
        )
        self.save_hotkey_button.grid(row=0, column=3, padx=(0, 8), pady=(0, 8))

        self.start_screen_translate_button = ttk.Button(
            screen_translate_frame,
            text="立即截图翻译",
            command=self.trigger_screen_translate,
            style="Accent.TButton",
        )
        self.start_screen_translate_button.grid(row=0, column=4, pady=(0, 8))

        ttk.Label(screen_translate_frame, text="译文字号补偿", style="CardHint.TLabel").grid(row=1, column=0, padx=(0, 12), sticky="w")
        self.screen_translate_font_offset_spin = CleanNumberInput(
            screen_translate_frame,
            self.screen_translate_font_offset_var,
            SCREEN_TRANSLATE_FONT_OFFSET_MIN,
            SCREEN_TRANSLATE_FONT_OFFSET_MAX,
            self.colors,
            self.normal_font,
            command=self.on_screen_translate_setting_changed,
        )
        self.screen_translate_font_offset_spin.grid(row=1, column=1, padx=(0, 8), sticky="w")

        ttk.Label(
            screen_translate_frame,
            text="默认 Alt+D；先冻结画面，再拖选区域；Esc 退出。字号补偿支持负数。",
            style="CardHint.TLabel",
        ).grid(row=1, column=2, columnspan=3, sticky="w")

    def _build_editor_area(self, parent):
        editor_frame = ttk.Frame(parent, style="Workbench.TFrame")
        editor_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 12))
        editor_frame.columnconfigure(0, weight=1, uniform="editor_columns")
        editor_frame.columnconfigure(1, weight=1, uniform="editor_columns")
        editor_frame.rowconfigure(0, weight=1)

        input_frame = ttk.LabelFrame(editor_frame, text="原文输入", style="Editor.TLabelframe", padding=(12, 10, 12, 12))
        input_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        output_frame = ttk.LabelFrame(editor_frame, text="译文输出", style="Editor.TLabelframe", padding=(12, 10, 12, 12))
        output_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        self.input_text = self._build_text_panel(input_frame, bg=self.colors["surface"])
        self.output_text = self._build_text_panel(output_frame, bg="#F8FBFF")

    def _build_text_panel(self, parent, bg):
        text = scrolledtext.ScrolledText(
            parent,
            wrap=tk.WORD,
            height=13,
            font=self.editor_font,
            bg=bg,
            fg=self.colors["ink"],
            insertbackground=self.colors["accent"],
            selectbackground="#BFDBFE",
            selectforeground=self.colors["ink"],
            borderwidth=0,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=self.colors["line"],
            highlightcolor=self.colors["accent"],
            padx=12,
            pady=12,
            undo=True,
        )
        text.pack(fill=tk.BOTH, expand=True)
        return text

    def _build_action_bar(self, parent):
        button_frame = ttk.Frame(parent, style="Workbench.TFrame")
        button_frame.pack(fill=tk.X, pady=(0, 12))
        button_frame.columnconfigure(0, weight=2)
        button_frame.columnconfigure((1, 2, 3, 4), weight=1)

        self.translate_button = ttk.Button(button_frame, text="开始翻译", command=self.translate, style="Accent.TButton")
        self.translate_button.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        self.clear_button = ttk.Button(button_frame, text="清空工作台", command=self.clear, style="Secondary.TButton")
        self.clear_button.grid(row=0, column=1, padx=8, sticky="ew")

        self.swap_button = ttk.Button(button_frame, text="交换语言", command=self.swap_languages, style="Secondary.TButton")
        self.swap_button.grid(row=0, column=2, padx=8, sticky="ew")

        self.copy_button = ttk.Button(button_frame, text="复制译文", command=self.copy_result, style="Secondary.TButton")
        self.copy_button.grid(row=0, column=3, padx=8, sticky="ew")

        self.help_button = ttk.Button(button_frame, text="使用说明", command=self.show_help, style="Ghost.TButton")
        self.help_button.grid(row=0, column=4, padx=(8, 0), sticky="ew")

    def _build_status_bar(self, parent):
        status_frame = ttk.Frame(parent, style="Status.TFrame", padding=(12, 8, 12, 8))
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)

        self.status_var = tk.StringVar(value="就绪")
        self.status_indicator = ttk.Label(status_frame, text="●", style="StatusDot.TLabel")
        self.status_indicator.pack(side=tk.LEFT, padx=(0, 8))

        status_bar = ttk.Label(status_frame, textvariable=self.status_var, anchor=tk.W, style="StatusText.TLabel")
        status_bar.pack(fill=tk.X, side=tk.LEFT, expand=True)

    def update_language_route(self, *_args):
        if hasattr(self, "route_var") and hasattr(self, "source_language_var") and hasattr(self, "language_var"):
            self.route_var.set(f"{self.source_language_var.get()}  →  {self.language_var.get()}")
    
    def set_status(self, message, has_error=False, busy=False):
        self.status_var.set(message)
        if has_error:
            color = self.colors["danger"]
        elif busy:
            color = self.colors["warn"]
        else:
            color = self.colors["ok"]
        self.status_indicator.config(foreground=color)

    def get_screen_translate_context(self):
        source_lang_display = self.source_language_var.get()
        target_lang_display = self.language_var.get()
        return {
            "model": self.model_var.get(),
            "source_language": LANGUAGE_MAP[source_lang_display],
            "target_language": LANGUAGE_MAP[target_lang_display],
            "source_language_display": source_lang_display,
            "target_language_display": target_lang_display,
            "font_size_offset": self.app_settings.screen_translate_font_size_offset,
        }

    def _read_screen_translate_font_offset(self):
        raw_value = self.screen_translate_font_offset_var.get().strip()
        try:
            offset = int(raw_value)
        except ValueError:
            self.set_status("译文字号补偿必须是整数", has_error=True)
            return None
        offset = max(SCREEN_TRANSLATE_FONT_OFFSET_MIN, min(SCREEN_TRANSLATE_FONT_OFFSET_MAX, offset))
        self.screen_translate_font_offset_var.set(str(offset))
        return offset

    def on_screen_translate_setting_changed(self):
        self.apply_screen_translate_settings(initial=False)

    def apply_screen_translate_settings(self, initial=False):
        hotkey = self.screen_translate_hotkey_var.get().strip().lower() or "alt+d"
        enabled = bool(self.screen_translate_enabled_var.get())
        font_size_offset = self._read_screen_translate_font_offset()
        if font_size_offset is None:
            return
        self.screen_translate_hotkey_var.set(hotkey)
        self.app_settings = AppSettings(
            screen_translate_enabled=enabled,
            screen_translate_hotkey=hotkey,
            screen_translate_font_size_offset=font_size_offset,
        )
        try:
            if self.hotkey_manager:
                self.hotkey_manager.update(hotkey, enabled)
            save_settings(self.app_settings)
        except HotkeyError as exc:
            self.screen_translate_enabled_var.set(False)
            self.app_settings.screen_translate_enabled = False
            save_settings(self.app_settings)
            self.set_status(f"截图翻译快捷键无效：{exc}", has_error=True)
            return

        if initial:
            if enabled:
                self.set_status(f"就绪，截图翻译快捷键：{hotkey.upper()}")
            return
        if enabled:
            self.set_status(f"截图翻译已启用：{hotkey.upper()}")
        else:
            self.set_status("截图翻译已关闭")

    def handle_hotkey_error(self, message):
        self.screen_translate_enabled_var.set(False)
        self.app_settings.screen_translate_enabled = False
        save_settings(self.app_settings)
        self.set_status(message, has_error=True)

    def trigger_screen_translate(self):
        if not self.screen_translate_enabled_var.get():
            self.set_status("截图翻译未启用", has_error=True)
            return
        if self.screen_translator:
            self.screen_translator.start()

    def on_close(self):
        if self.hotkey_manager:
            self.hotkey_manager.stop()
        if self.screen_translator:
            self.screen_translator.close()
        self.root.destroy()
    
    def translate(self):
        input_text = self.input_text.get("1.0", tk.END).strip()
        if not input_text:
            self.set_status("请输入要翻译的文本", has_error=True)
            return
        
        selected_model = self.model_var.get()
        source_lang_display = self.source_language_var.get()
        target_lang_display = self.language_var.get()
        source_language = LANGUAGE_MAP[source_lang_display]
        target_language = LANGUAGE_MAP[target_lang_display]

        self.set_status(f"正在使用 {selected_model} 从 {source_lang_display} 翻译到 {target_lang_display}", busy=True)
        self.translate_button.config(state=tk.DISABLED)
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert("1.0", "翻译中，请稍候...")

        threading.Thread(
            target=self._translate_in_background,
            args=(input_text, selected_model, target_language, source_language, source_lang_display, target_lang_display),
            daemon=True,
        ).start()

    def _translate_in_background(self, input_text, selected_model, target_language, source_language, source_lang_display, target_lang_display):
        try:
            translated_text = translate_text(
                input_text,
                model=selected_model,
                target_language=target_language,
                source_language=source_language,
                target_language_display=target_lang_display,
                source_language_display=source_lang_display,
            )
            self.root.after(
                0,
                self._finish_translation,
                translated_text,
                f"使用{selected_model}从{source_lang_display}翻译到{target_lang_display}完成",
                False,
            )
        except Exception as e:
            self.root.after(0, self._finish_translation, "", f"翻译出错: {str(e)}", True)

    def _finish_translation(self, translated_text, status_text, has_error):
        self.output_text.delete("1.0", tk.END)
        if translated_text:
            self.output_text.insert("1.0", translated_text)
        self.set_status(status_text, has_error=has_error)
        self.translate_button.config(state=tk.NORMAL)
    
    def clear(self):
        self.input_text.delete("1.0", tk.END)
        self.output_text.delete("1.0", tk.END)
        self.set_status("工作台已清空")
    
    def swap_languages(self):
        current_source = self.source_language_var.get()
        current_target = self.language_var.get()
        
        if current_source == "自动检测":
            self.set_status("自动检测语言不能交换，请先指定源语言", has_error=True)
            return
        
        self.source_language_var.set(current_target)
        self.language_var.set(current_source)
        self.set_status(f"已交换语言：{current_target} ↔ {current_source}")
    
    def copy_result(self):
        result_text = self.output_text.get("1.0", tk.END).strip()
        
        if not result_text:
            self.set_status("没有可复制的译文", has_error=True)
            return
        
        self.root.clipboard_clear()
        self.root.clipboard_append(result_text)
        self.set_status("译文已复制到剪贴板")
    
    def show_help(self):
        help_window = tk.Toplevel(self.root)
        help_window.title("使用说明")
        help_window.geometry("620x520")
        help_window.minsize(560, 460)
        help_window.configure(bg=self.colors["shell"])
        help_window.transient(self.root)
        
        help_frame = ttk.Frame(help_window, style="Workbench.TFrame", padding=(22, 20, 22, 18))
        help_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)
        help_frame.rowconfigure(1, weight=1)
        help_frame.columnconfigure(0, weight=1)
        
        header = ttk.Frame(help_frame, style="Hero.TFrame", padding=(14, 12, 14, 12))
        header.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="翻译工作台速查", style="HeroTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="按路径选择语言，输入原文，输出区只保留译文。", style="HeroSub.TLabel").grid(row=1, column=0, sticky="w", pady=(6, 0))
        
        help_text = scrolledtext.ScrolledText(
            help_frame,
            wrap=tk.WORD,
            font=self.normal_font,
            bg=self.colors["surface"],
            fg=self.colors["ink"],
            insertbackground=self.colors["accent"],
            selectbackground="#BFDBFE",
            selectforeground=self.colors["ink"],
            borderwidth=0,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=self.colors["line"],
            padx=14,
            pady=14,
        )
        help_text.grid(row=1, column=0, sticky="nsew")
        
        help_content = """翻译路径
- 模型决定响应速度和表达稳定性，默认 gpt-4o。
- 源语言不确定时保持自动检测；需要使用交换语言时，先手动指定源语言。
- 目标语言是最终输出语言。

文本翻译
- 在左侧输入原文，点击“开始翻译”。
- 右侧只显示译文，可直接点击“复制译文”。
- “清空工作台”会同时清空原文和译文。

截图翻译
- 开启“屏幕取词”后，默认使用 Alt+D。
- 触发后画面会冻结，拖选需要识别的区域。
- 译文字号补偿会在 OCR 估算字号后叠加，支持负数。
- 按 Esc 退出截图翻译。

异常处理
- 翻译需要网络连接。
- 首次截图翻译会加载 OCR 引擎，等待几秒是正常行为。
- 如果快捷键冲突，换一个组合键后保存。"""
        
        help_text.insert("1.0", help_content)
        help_text.config(state="disabled")
        
        close_button = ttk.Button(help_frame, text="知道了", command=help_window.destroy, style="Accent.TButton")
        close_button.grid(row=2, column=0, sticky="e", pady=(14, 0))

def main():
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    enable_dpi_awareness()
    
    # 创建并运行UI
    root = tk.Tk()
    TranslatorApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()