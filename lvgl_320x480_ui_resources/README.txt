LVGL 320×480 静态 UI 资源包

目录：
- png/background_320x480.png：纯背景光效
- png/panel_main_296x456.png：主玻璃容器
- png/panel_status_288x52.png：顶部状态栏
- png/panel_task_288x150.png：任务名称区域
- png/panel_metric_136x104.png：P/E Core 卡片
- png/panel_small_136x76.png：MEM/SWAP 卡片
- png/panel_footer_288x62.png：底部运行信息卡片
- svg/*.svg：P/E、内存、Swap、任务、时钟、运行状态等图标
- layout.json：推荐坐标
- preview_320x480.png：组合预览

建议：
1. 背景图固定铺满 320×480。
2. 面板 PNG 可直接叠加，也可只参考其视觉参数后在 LVGL 中用半透明对象实现。
3. 所有动态文字、百分比、柱状图和状态文字都由 LVGL 绘制。
4. SVG 图标为 128×128 viewBox，可按需缩放。

480×320 横屏固件：
1. layout_landscape_480x320.json 是横屏素材位置和动态控件坐标的唯一配置。
2. 在项目根目录执行 python3 tools/build_dashboard_assets.py。
3. 脚本会生成 preview_480x320.png、main/assets/dashboard_generated/ 和
   main/APP/dashboard_layout.h。
4. 原始 PNG/SVG 不会被修改，替换素材或改坐标后可直接重新生成。
5. 横屏背景直接使用 background_320x480.png，旋转 90 度后得到 480×320，不拉伸。
6. 面板不再缩放 PNG，而是按 panel_styles 直接绘制半透明填充和等比例圆角边框。
7. 面板条目中的 radius 是像素半径，四个角始终使用相同的圆形几何。
8. main/APP/dashboard_font_zh.c 是 16px 中文字体，覆盖动态中文任务标题。
