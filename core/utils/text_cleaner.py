import re


def clean_text(text: str) -> str:
    if not text:
        return ""

    # ===== 1. 去除各类括号内容（中文、英文、方括号、书名号） =====
    text = re.sub(r'【[^】]*】', '', text)
    text = re.sub(r'《[^》]*》', '', text)
    text = re.sub(r'[（(][^）)]*[）)]', '', text)

    # ===== 2. 去除版本标记后缀 =====
    text = re.sub(r'_kgg-dec$', '', text)
    text = re.sub(r'_kgg$', '', text)
    text = re.sub(r'_dec$', '', text)

    # ===== 3. 去除所有特殊符号 =====
    # 去除 # 及 #Vocal# 类标记
    text = re.sub(r'#\w+#', '', text)
    text = re.sub(r'#', '', text)

    # 去除 < > 及内容（如 <vocal: mpi>）
    text = re.sub(r'<[^>]*>', '', text)

    # 去除各种特殊符号：引号、斜杠、冒号、问号、感叹号、波浪号等
    text = text.replace('"', '')
    text = text.replace("'", '')
    text = text.replace('/', '')
    text = text.replace('\\', '')
    text = text.replace(':', '')
    text = text.replace(';', '')
    text = text.replace('?', '')
    text = text.replace('！', '')
    text = text.replace('!', '')
    text = text.replace('。', '')
    text = text.replace('.', '')      # 所有句点都去掉
    text = text.replace('、', '')
    text = text.replace('，', '')
    text = text.replace(',', '')
    text = text.replace('~', '')
    text = text.replace('～', '')
    text = text.replace('・', '')
    text = text.replace('·', '')
    text = text.replace('…', '')
    text = text.replace('♪', '')
    text = text.replace('♡', '')
    text = text.replace('★', '')
    text = text.replace('†', '')
    text = text.replace('♯', '')
    text = text.replace('♫', '')
    text = text.replace('&', '')
    text = text.replace('+', '')
    text = text.replace('=', '')
    text = text.replace('*', '')
    text = text.replace('□', '')

    # 去除 - 连字符
    text = text.replace('-', '')

    # ===== 4. 清理多余空格 =====
    text = re.sub(r'\s+', '', text)  # 直接去掉所有空格

    # ===== 5. 转小写 =====
    text = text.lower()

    return text