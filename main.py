import logging
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext
import os
import sys
from tkinter import font as tkfont
import json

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


def translate_text(text, model="gpt-4", target_language="Chinese (Simplified)", source_language="[Detect language automatically]"):
    if "deepseek" in model:
        # 调用deepl翻译
        result, _sikao = deepseek(model,text,target_language, source_language)
        if "r1" in model:
            #data = f"思考：\n{sikao}\n\n回答：\n{result}"
            return result
        else:
            return result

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
    data = {
        "model": model,
        "top_p": 0.3,
        "messages": [{
            "role": "user",
            "content": f"How would a {target_language} speaker say, \"{text}\", a suggested word/phrase from {source_language}. Ensure the context, meaning and tone of the entire suggested word/phrase, each word, is matched in {target_language}. Your entire output is strictly the suggested translation of the word/phrase in {target_language} only. Strictly, do not suggest a {source_language} word/phrase in your output."
        }],
        "temperature": 0.3,
        "stream": False
    }

    try:
        res = requests.post(url, headers=headers, json=data, timeout=60)
        res.encoding = 'utf-8'
        result = res.json()
        return result['choices'][0]['message']['content']
    except Exception as e:
        logging.warning(f'翻译失败: {str(e)}')
        return text

def deepseek(model,text,target_language="Chinese (Simplified)", source_language="[Detect language automatically]"):
    import requests

    url = "https://openai-forward-api.topwidgets.cn/v1/chat/completions/stream"
    # payload = "{\"model\":\"deepseek-" + model + "\",\"messages\":[{\"role\":\"user\",\"content\":\"" + text + "\"}]}"
    data = {
        'model': model,
        'messages': [
            {
                'role': 'user',
                'content': f'一个说{target_language}的人会怎么说"{text}"，这是一个从{source_language}建议的词/短语。请确保整个建议的词/短语，每个词的上下文，含义和语气都在{target_language}中得到匹配。你的整个输出严格地只是该词/短语在{target_language}的建议翻译。严格地说，不要在你的输出中建议一个{source_language}的词/短语。'
            }
        ]
    }
    print(data)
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

class TranslatorApp:
    def __init__(self, root):
        # 应用主题
        self.root = root
        self.style = ttk.Style(root)
        available_themes = set(self.style.theme_names())
        self.style.theme_use("vista" if "vista" in available_themes else "clam")
        
        # 设置应用图标
        self.root.title("AI翻译助手")
        self.root.geometry("850x1050")
        
        # 设置渐变背景色
        self.bg_color1 = "#f5f7fa"  # 浅灰白色
        self.bg_color2 = "#6c5ce7"  # 紫色
        self.root.configure(bg=self.bg_color1)
        
        # 设置窗口大小固定，不可调整
        # self.root.resizable(False, False)
        
        # 加载和设置图标
        try:
            # 尝试加载ICO格式图标
            icon_path = resource_path("app_icon.ico")
            if os.path.exists(icon_path):
                self.root.iconbitmap(icon_path)
            
            # 加载SVG图标作为标题图标
            svg_path = resource_path("translate_icon.svg")
            if os.path.exists(svg_path):
                # 这里我们不直接使用SVG，而是在界面中显示它
                pass
        except Exception as e:
            logging.warning(f"加载图标失败: {str(e)}")
            pass
        
        # 创建自定义字体
        self.title_font = tkfont.Font(family="Microsoft YaHei UI", size=22, weight="bold")
        self.normal_font = tkfont.Font(family="Microsoft YaHei UI", size=10)
        self.button_font = tkfont.Font(family="Microsoft YaHei UI", size=11, weight="bold")
        
        # 自定义样式 - 现代化风格
        self.style.configure("TFrame", background=self.bg_color1)
        self.style.configure("TLabel", background=self.bg_color1, foreground="#333333", font=self.normal_font)
        self.style.configure("TLabelframe", background=self.bg_color1)
        self.style.configure("TLabelframe.Label", font=("Microsoft YaHei UI", 11, "bold"), background=self.bg_color1, foreground="#333333")
        
        # 按钮样式 - 渐变效果
        self.style.configure("Accent.TButton", font=self.button_font, padding=8, background="#6c5ce7")
        self.style.map("Accent.TButton",
                     foreground=[("pressed", "#AAAAAA"), ("active", "#AAAAAA"), ("!disabled", "#333333")], # 将正常状态下的文字颜色改为深灰色
                     background=[("pressed", "#5549c0"), ("active", "#6c5ce7"), ("!disabled", "#6c5ce7")])
        
        # 次要按钮样式 (例如，灰色或浅色)
        self.style.configure("Secondary.TButton", font=self.button_font, padding=8, background="#dcdde1") # 浅灰色背景
        self.style.map("Secondary.TButton",
                     foreground=[("pressed", "#2f3542"), ("active", "#2f3542"), ("!disabled", "#2f3542")], # 深灰色文字
                     background=[("pressed", "#b2bec3"), ("active", "#dfe6e9"), ("!disabled", "#dcdde1")]) # 不同状态下的背景色
        
        # 标题样式
        self.style.configure("Title.TLabel", font=self.title_font, background=self.bg_color1, foreground="#6c5ce7")
        
        # 创建主框架 - 添加圆角和阴影效果
        main_frame = ttk.Frame(root, padding="25")
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # 创建标题框架 - 带有渐变效果
        title_frame = ttk.Frame(main_frame)
        title_frame.pack(fill=tk.X, pady=(0, 15))
        
        # 标题 - 添加图标和动画效果
        title_label = ttk.Label(title_frame, text="AI 智能翻译助手", style="Title.TLabel")
        title_label.pack(side=tk.LEFT, pady=10)
        
        # 添加版本标签
        version_label = ttk.Label(title_frame, text="v2.1", background=self.bg_color1, foreground="#666666", font=("Microsoft YaHei UI", 10))
        version_label.pack(side=tk.RIGHT, pady=10, padx=5)
        
        # 控制区域框架 - 现代化卡片式设计
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=15)
        
        # 模型选择区域 - 添加图标和提示
        model_frame = ttk.LabelFrame(control_frame, text="翻译模型")
        model_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10), pady=5, anchor=tk.N)
        
        # 自定义下拉菜单样式
        self.style.configure("TCombobox", fieldbackground="#ffffff", foreground="#333333", 
                           arrowcolor="#333333", selectbackground='#a29bfe', selectforeground='white')
        # 移除奇怪的紫色背景设置，确保下拉箭头颜色可见
        
        self.model_var = tk.StringVar(value="gpt-4o")
        self.model_combo = ttk.Combobox(model_frame, textvariable=self.model_var, state="readonly", width=15, 
                                       font=("Microsoft YaHei UI", 10))
        self.model_combo["values"] = ("gpt-4", "gpt-4o", "gpt-4o-mini", "deepseek-r1", "deepseek-v3")
        self.model_combo.pack(padx=15, pady=12, fill=tk.X)
        self.model_combo.current(1)
        
        # 添加模型说明标签
        model_desc = ttk.Label(model_frame, text="选择翻译引擎", foreground="#666666", font=("Microsoft YaHei UI", 9))
        model_desc.pack(padx=15, pady=(0, 10), anchor=tk.W)
        
        # 源语言选择区域 - 添加图标和提示
        source_language_frame = ttk.LabelFrame(control_frame, text="源语言")
        source_language_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10, pady=5, anchor=tk.N)
        
        self.source_language_var = tk.StringVar(value="自动检测")
        self.source_language_combo = ttk.Combobox(source_language_frame, textvariable=self.source_language_var, state="readonly", width=15,
                                          font=("Microsoft YaHei UI", 10))
        self.source_language_combo["values"] = tuple(LANGUAGE_MAP.keys())
        self.source_language_combo.pack(padx=15, pady=12, fill=tk.X)
        self.source_language_combo.current(0)
        
        # 添加源语言说明标签
        source_lang_desc = ttk.Label(source_language_frame, text="选择源语言或自动检测", foreground="#666666", font=("Microsoft YaHei UI", 9))
        source_lang_desc.pack(padx=15, pady=(0, 10), anchor=tk.W)
        
        # 目标语言选择区域 - 添加图标和提示
        language_frame = ttk.LabelFrame(control_frame, text="目标语言")
        language_frame.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(10, 0), pady=5, anchor=tk.N)
        
        self.language_var = tk.StringVar(value="中文（简体）")
        self.language_combo = ttk.Combobox(language_frame, textvariable=self.language_var, state="readonly", width=15,
                                          font=("Microsoft YaHei UI", 10))
        # 过滤掉"自动检测"选项，因为目标语言不需要自动检测
        target_languages = [lang for lang in LANGUAGE_MAP.keys() if lang != "自动检测"]
        self.language_combo["values"] = tuple(target_languages)
        self.language_combo.pack(padx=15, pady=12, fill=tk.X)
        self.language_combo.current(0)
        
        # 添加目标语言说明标签
        lang_desc = ttk.Label(language_frame, text="选择目标翻译语言", foreground="#666666", font=("Microsoft YaHei UI", 9))
        lang_desc.pack(padx=15, pady=(0, 10), anchor=tk.W)
        
        # 输入区域 - 添加圆角和阴影效果
        input_frame = ttk.LabelFrame(main_frame, text="输入文本")
        input_frame.pack(fill=tk.BOTH, expand=True, pady=15)
        
        # 自定义文本区域样式
        self.input_text = scrolledtext.ScrolledText(
            input_frame, 
            wrap=tk.WORD, 
            height=10, 
            font=("Microsoft YaHei UI", 11),
            bg="#ffffff",  # 白色背景
            fg="#333333",  # 深色文字
            insertbackground="#6c5ce7",  # 光标颜色
            selectbackground="#a29bfe",  # 选中背景色
            selectforeground="white",  # 选中文字颜色
            borderwidth=1,
            relief="solid",
            padx=8,
            pady=8
        )
        self.input_text.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)
        
        # 按钮区域 - 使用 grid 布局
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=15)
        button_frame.columnconfigure((0, 1, 2, 3), weight=1) # 让按钮平均分布
        button_frame.columnconfigure(4, weight=0) # 帮助按钮靠右

        # 翻译按钮 - 主要操作按钮
        self.translate_button = ttk.Button(
            button_frame, 
            text="翻译", 
            command=self.translate,
            style="Accent.TButton"
        )
        self.translate_button.grid(row=0, column=0, padx=5, pady=5, sticky="ew")

        # 清空按钮
        self.clear_button = ttk.Button(
            button_frame, 
            text="清空", 
            command=self.clear,
            style="Secondary.TButton" # 应用次要样式
        )
        self.clear_button.grid(row=0, column=1, padx=5, pady=5, sticky="ew")

        # 语言交换按钮
        self.swap_button = ttk.Button(
            button_frame,
            text="交换语言",
            command=self.swap_languages,
            style="Secondary.TButton" # 应用次要样式
        )
        self.swap_button.grid(row=0, column=2, padx=5, pady=5, sticky="ew")

        # 复制结果按钮
        self.copy_button = ttk.Button(
            button_frame,
            text="复制结果",
            command=self.copy_result,
            style="Secondary.TButton" # 应用次要样式
        )
        self.copy_button.grid(row=0, column=3, padx=5, pady=5, sticky="ew")

        # 添加帮助按钮 (靠右)
        self.help_button = ttk.Button(
            button_frame,
            text="帮助",
            command=self.show_help,
            width=10 # 固定宽度可能更好
        )
        self.help_button.grid(row=0, column=4, padx=15, pady=5, sticky="e")
        
        # 输出区域 - 添加圆角和阴影效果
        output_frame = ttk.LabelFrame(main_frame, text="翻译结果")
        output_frame.pack(fill=tk.BOTH, expand=True, pady=15)
        
        # 自定义文本区域样式
        self.output_text = scrolledtext.ScrolledText(
            output_frame, 
            wrap=tk.WORD, 
            height=10, 
            font=("Microsoft YaHei UI", 11),
            bg="#ffffff",  # 白色背景
            fg="#333333",  # 深色文字
            insertbackground="#6c5ce7",  # 光标颜色
            selectbackground="#a29bfe",  # 选中背景色
            selectforeground="white",  # 选中文字颜色
            borderwidth=1,
            relief="solid",
            padx=8,
            pady=8
        )
        self.output_text.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)
        
        # 状态栏 - 现代化设计
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=10)
        
        self.status_var = tk.StringVar()
        self.status_var.set("就绪")
        
        # 添加状态图标
        self.status_indicator = ttk.Label(
            status_frame,
            text="●",
            foreground="#00b894",  # 绿色表示就绪
            background=self.bg_color1,
            font=("Microsoft YaHei UI", 12)
        )
        self.status_indicator.pack(side=tk.LEFT, padx=(0, 5))
        
        # 状态文本
        status_bar = ttk.Label(
            status_frame, 
            textvariable=self.status_var, 
            relief=tk.FLAT, 
            anchor=tk.W,
            font=("Microsoft YaHei UI", 9),
            padding=(5, 2),
            background=self.bg_color1,
            foreground="#333333"  # 深色文字
        )
        status_bar.pack(fill=tk.X, side=tk.LEFT)
    
    def translate(self):
        input_text = self.input_text.get("1.0", tk.END).strip()
        if not input_text:
            self.status_var.set("错误：请输入要翻译的文本")
            self.status_indicator.config(foreground="#ff7675")  # 红色表示错误
            return
        
        selected_model = self.model_var.get()
        source_lang_display = self.source_language_var.get()
        target_lang_display = self.language_var.get()
        source_language = LANGUAGE_MAP[source_lang_display]
        target_language = LANGUAGE_MAP[target_lang_display]

        self.status_indicator.config(foreground="#fdcb6e")
        self.status_var.set(f"正在使用{selected_model}从{source_lang_display}翻译到{target_lang_display}...")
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
        self.status_var.set(status_text)
        self.status_indicator.config(foreground="#ff7675" if has_error else "#00b894")
        self.translate_button.config(state=tk.NORMAL)
    
    def clear(self):
        # 添加简单的清空动画效果
        self.input_text.delete("1.0", tk.END)
        self.output_text.delete("1.0", tk.END)
        self.status_var.set("已清空")
        self.status_indicator.config(foreground="#00b894")  # 绿色表示就绪
    
    def swap_languages(self):
        # 获取当前源语言和目标语言
        current_source = self.source_language_var.get()
        current_target = self.language_var.get()
        
        # 如果源语言是"自动检测"，则不进行交换
        if current_source == "自动检测":
            self.status_var.set("自动检测语言无法交换")
            self.status_indicator.config(foreground="#ff7675")  # 红色表示错误
            return
        
        # 交换语言
        self.source_language_var.set(current_target)
        self.language_var.set(current_source)
        
        # 更新状态
        self.status_var.set(f"已交换语言: {current_target} ↔ {current_source}")
        self.status_indicator.config(foreground="#00b894")  # 绿色表示成功
    
    def copy_result(self):
        # 获取翻译结果
        result_text = self.output_text.get("1.0", tk.END).strip()
        
        if not result_text:
            self.status_var.set("错误：没有可复制的翻译结果")
            self.status_indicator.config(foreground="#ff7675")  # 红色表示错误
            return
        
        # 复制到剪贴板
        self.root.clipboard_clear()
        self.root.clipboard_append(result_text)
        
        # 更新状态
        self.status_var.set("翻译结果已复制到剪贴板")
        self.status_indicator.config(foreground="#00b894")  # 绿色表示成功
    
    def show_help(self):
        # 创建帮助对话框
        help_window = tk.Toplevel(self.root)
        help_window.title("使用帮助")
        help_window.geometry("500x400")
        help_window.configure(bg=self.bg_color1)
        help_window.resizable(False, False)
        
        # 帮助内容
        help_frame = ttk.Frame(help_window, padding=20)
        help_frame.pack(fill=tk.BOTH, expand=True)
        
        help_title = ttk.Label(help_frame, text="AI翻译助手使用指南", style="Title.TLabel")
        help_title.pack(pady=(0, 20))
        
        help_text = scrolledtext.ScrolledText(
            help_frame,
            wrap=tk.WORD,
            font=("Microsoft YaHei UI", 10),
            bg="#ffffff", # 改为白色背景，与主窗口文本框一致
            fg="#333333", # 改为深灰色文字
            height=15,
            padx=10,
            pady=10
        )
        help_text.pack(fill=tk.BOTH, expand=True)
        
        # 帮助内容
        help_content = """使用说明：

1. 选择翻译模型：
   - gpt-4：标准模型，适合大多数翻译需求
   - gpt-4o：优化模型，翻译质量更高
   - gpt-4o-mini：轻量模型，速度更快

2. 选择源语言：
   - 自动检测：自动识别输入文本的语言
   - 也可以手动选择源语言，提高翻译准确性

3. 选择目标语言：
   - 支持中文、英文、日文、印尼语和西班牙语

4. 在输入框中输入需要翻译的文本

5. 点击"翻译"按钮开始翻译

6. 翻译结果将显示在下方的结果框中

7. 使用"清空"按钮可以清除输入和输出内容

注意事项：
- 翻译过程需要网络连接
- 较长文本的翻译可能需要更多时间
- 如遇到翻译错误，请检查网络连接
- 使用"交换语言"按钮可快速切换源语言和目标语言
- 使用"复制结果"按钮可将翻译结果复制到剪贴板"""
        
        help_text.insert("1.0", help_content)
        help_text.config(state="disabled")  # 设置为只读
        
        # 关闭按钮
        close_button = ttk.Button(
            help_frame,
            text="关闭",
            command=help_window.destroy,
            style="Accent.TButton" # 帮助窗口的关闭按钮保持主要样式
        )
        close_button.pack(pady=15)

def main():
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # 创建并运行UI
    root = tk.Tk()
    TranslatorApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()