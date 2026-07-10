# ============================================================
# 1. 侧边栏样式
# ============================================================
NAV_LIGHT_QSS = """
NavigationInterface {
    background: #f7f8fa;
    border-right: 1px solid #e5e6eb;
}
NavigationIndicator {
    width: 0px !important;
    opacity: 0 !important;
}
NavigationPushButton {
    min-height: 44px;
    margin: 4px 6px;
    border-radius: 10px;
    padding-left: 16px;
    font-size: 14px;
    color: #4e5969;
    background: transparent;
    border: none;
    outline: none;
}
NavigationPushButton:hover {
    background: #eef2ff;
    color: #1d2129;
}
NavigationPushButton:checked {
    background: #e0eaff !important;
    color: #165dff !important;
    font-weight: 500;
}
NavigationPushButton:pressed {
    background: #c9d8ff;
}
"""


# ============================================================
# 2. 全局统一样式（按钮、标签、文本框、下拉框、滚动条）
# ============================================================
GLOBAL_COMMON_QSS = """
/* ---- 按钮 ---- */
PushButton {
    font-size: 13px;
    padding: 2px 12px;          /* 上下2px，左右12px（上下减少） */
    min-height: 18px;           /* 最小高度18px（原26px） */
    max-height: 22px;           /* 最大高度22px（原32px） */
    min-width: 50px;
    border-radius: 4px;
    border: 1px solid #d0d7e3;
    background: #ffffff;
}
PushButton:hover {
    background: #f2f3f5;
}
PushButton:pressed {
    background: #e5e6eb;
}

/* ---- 主按钮（亮蓝色） ---- */
PushButton[objectName="primaryBtn"] {
    background-color: #4FC3F7;
    color: white;
    border: none;
}
PushButton[objectName="primaryBtn"]:hover {
    background-color: #81D4FA;
}
PushButton[objectName="primaryBtn"]:pressed {
    background-color: #29B6F6;
}

/* ---- 危险按钮 ---- */
PushButton[objectName="dangerBtn"] {
    background-color: #ef4444;
    color: white;
    border: none;
}
PushButton[objectName="dangerBtn"]:hover {
    background-color: #dc2626;
}

/* ---- 标签 ---- */
BodyLabel {
    font-size: 12px;
    color: #1f2937;
}
TitleLabel {
    font-size: 18px;/*页面标题字体大小*/
    font-weight: bold;
}

/* ---- 文本框 ---- */
QTextEdit {
    font-size: 12px;
    padding: 4px 6px;
    min-height: 60px;
    border-radius: 4px;
    border: 1px solid #d0d7e3;
    background: #ffffff;
}

/* ---- 下拉框 ---- */
ComboBox {
    font-size: 12px;
    min-height: 18px;           /* 最小高度（原26px） */
    max-height: 22px;           /* 最大高度（原32px） */
    padding: 2px 8px;           /* 上下2px，左右8px */
    border-radius: 4px;
    border: 1px solid #d0d7e3;
    background: #ffffff;
    min-width: 60px;
}

/* ---- 卡片 ---- */
CardWidget {
    border-radius: 6px;
    padding: 4px;
    border: 1px solid #e5e6eb;
    background: #f0f2f5;
}

/* ---- Pivot 标签 ---- */
Pivot QPushButton {
    font-size: 12px;
    padding: 6px 12px;
}


/* ============================================================
   3. 滚动条（灰色偏黑、细长圆角）
   ============================================================ */

/* ---- 垂直滚动条 ---- */
QScrollBar:vertical {
    width: 6px;
    background: transparent;
    margin: 0px;
    border: none;
}
QScrollBar::handle:vertical {
    background: #9ca3af;
    border-radius: 3px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: #8a94a6;
}
QScrollBar::handle:vertical:pressed {
    background: #6b7280;
}
QScrollBar::sub-line:vertical,
QScrollBar::add-line:vertical {
    height: 0px;
    border: none;
    background: none;
}
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    background: transparent;
}

/* ---- 水平滚动条 ---- */
QScrollBar:horizontal {
    height: 6px;
    background: transparent;
    margin: 0px;
    border: none;
}
QScrollBar::handle:horizontal {
    background: #9ca3af;
    border-radius: 3px;
    min-width: 30px;
}
QScrollBar::handle:horizontal:hover {
    background: #8a94a6;
}
QScrollBar::handle:horizontal:pressed {
    background: #6b7280;
}
QScrollBar::sub-line:horizontal,
QScrollBar::add-line:horizontal {
    width: 0px;
    border: none;
    background: none;
}
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {
    background: transparent;
}
/* ---- 滚动区域背景透明（解决灰色背景问题） ---- */
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
/* ---- 内容区域背景（白偏灰，与侧边栏稍有区别） ---- */
QStackedWidget {
    background-color: #f0f2f5;   /* 比侧边栏 #f7f8fa 深一点点，视觉上有区分但不突兀 */
}

/* ---- 复选框 ---- */
CheckBox {
    font-size: 13px;
    spacing: 6px;
    color: #1f2937;
}
CheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #d0d7e3;
    background: #ffffff;
}
CheckBox::indicator:checked {
    background-color: #4FC3F7;
    border-color: #4FC3F7;
}
CheckBox::indicator:hover {
    border-color: #4FC3F7;
}

"""