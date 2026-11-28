# 识屏挂机助手（Windows）

可视化识屏辅助：看到通用 `[F]` 提示就按交互键（采集/屠宰等）；活怪头顶红血条则按攻击键（默认鼠标左键）；右侧出现 **「超出战利品拾取范围。」** 或连按 F 无效时自动靠近再试；没有目标时朝白色菱形标记移动或转身搜索。

> 仅使用截屏 + 系统键鼠模拟，不读内存、不注入。仍可能违反游戏用户协议，请自担风险。

## 环境要求

- Windows 10/11
- [Python 3.11+](https://www.python.org/downloads/)（安装时勾选 **Add python.exe to PATH**）

## 一键安装与启动

1. 双击 [`scripts/setup_windows.bat`](scripts/setup_windows.bat)  
   会创建 `.venv` 并安装 `requirements.txt`
2. 双击 [`scripts/run_gui.bat`](scripts/run_gui.bat) 打开界面
3. 游戏建议 **无边框窗口**；若按键无效，右键 bat **以管理员身份运行**
4. 点「开始」或按 **F8**；**F9** 停止（可在界面修改）

## 界面说明

- **交互键 / 攻击键 / 前进键**：与游戏键位保持一致（攻击键填 `left` 表示鼠标左键）
- **启用交互 / 打怪 / 寻标 / 转身 / 超距靠近**：按需勾选组合
- **靠近时长 / 卡住重试次数**：距离不够时短步进参数
- **预览识屏画面**：调试匹配框与标记点
- **保存配置**：写入根目录 `config.yaml`

## 工作优先级

1. 右侧系统提示匹配到「超出战利品拾取范围」→ 前进靠近  
2. 中心匹配到 `[F]` 键位框 → 按交互键；连续多次仍在 → 靠近  
3. 中上部检出红血条 → 攻击  
4. 跟着白色标记太久仍采不到 → 掉头（`patrol_empty_ms`）  
5. 白色菱形标记 → 转向并前进  
6. **折返巡逻**：单向走 `patrol_leg_ms` 后掉头走回（两小区域来回；单程不被 empty 抢断）  
7. 否则缓慢转身搜索  

采集花时建议勾选「启用折返巡逻」：单程时长按两坨花之间的距离调；掉头不够 180° 就加大「折返掉头像素」。靠近/交互时会刷新计时，不会刚贴近目标就被折返回去。

## 自定义超距提示模板

把失败提示截成小图（尽量只含那一行字），放到：

`templates/out_of_range/`

已内置：`loot_out_of_range.png`（超出战利品拾取范围）。

交互模板：`templates/interact_prompt.png`（仅 `[F]` 方框，不绑定「屠宰/采花」文案）。

## 离线检测自测（可选）

在项目根目录、已安装依赖后：

```bash
python scripts/offline_test.py
```

会用 `assets/sample_*.jpg/png` 验证 F / 红血条 / 超距提示。

## 目录结构

```
config.yaml
requirements.txt
scripts/setup_windows.bat
scripts/run_gui.bat
scripts/offline_test.py
templates/interact_prompt.png
templates/out_of_range/loot_out_of_range.png
src/main.py
src/gui.py
src/bot.py
src/detect.py
src/control.py
src/screen.py
src/config.py
```
