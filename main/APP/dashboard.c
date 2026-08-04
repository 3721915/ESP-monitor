#include "dashboard.h"

#include <stdio.h>
#include <string.h>

#include "dashboard_assets.h"
#include "dashboard_layout.h"
#include "lvgl.h"

LV_FONT_DECLARE(dashboard_font_zh);

#define HISTORY_POINTS UI_HISTORY_POINTS
#define DATA_TIMEOUT_MS 5000

typedef struct {
    QueueHandle_t data_queue;
    TickType_t last_packet_tick;
    bool has_packet;
    codex_status_t displayed_status;
    lv_obj_t *p_value;
    lv_obj_t *e_value;
    lv_obj_t *memory_value;
    lv_obj_t *swap_value;
    lv_obj_t *status_icon;
    lv_obj_t *status_text;
    lv_obj_t *task_text;
    lv_obj_t *elapsed_text;
    lv_obj_t *stage_text;
    lv_obj_t *p_bars[HISTORY_POINTS];
    lv_obj_t *e_bars[HISTORY_POINTS];
    uint8_t p_history[HISTORY_POINTS];
    uint8_t e_history[HISTORY_POINTS];
} dashboard_ui_t;

static dashboard_ui_t ui;

static const lv_color_t COLOR_WHITE = LV_COLOR_MAKE(0xF8, 0xFA, 0xFF);
static const lv_color_t COLOR_MUTED = LV_COLOR_MAKE(0xC2, 0xC7, 0xD4);
static const lv_color_t COLOR_BLUE = LV_COLOR_MAKE(0x16, 0x88, 0xF5);
static const lv_color_t COLOR_GREEN = LV_COLOR_MAKE(0x20, 0xD8, 0x73);
static const lv_color_t COLOR_PURPLE = LV_COLOR_MAKE(0x91, 0x5C, 0xF6);
static const lv_color_t COLOR_RED = LV_COLOR_MAKE(0xEF, 0x44, 0x44);
static const lv_color_t COLOR_AMBER = LV_COLOR_MAKE(0xF4, 0xB7, 0x15);

static lv_obj_t *make_label(lv_obj_t *parent, const char *text, const lv_font_t *font,
                            lv_color_t color, lv_coord_t x, lv_coord_t y,
                            lv_coord_t width, lv_text_align_t align)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_label_set_text(label, text);
    lv_obj_set_pos(label, x, y);
    lv_obj_set_width(label, width);
    lv_obj_set_style_text_font(label, font, 0);
    lv_obj_set_style_text_color(label, color, 0);
    lv_obj_set_style_text_align(label, align, 0);
    lv_label_set_long_mode(label, LV_LABEL_LONG_CLIP);
    return label;
}

static void keep_label_on_one_line(lv_obj_t *label, lv_coord_t height)
{
    lv_obj_set_height(label, height);
    lv_label_set_long_mode(label, LV_LABEL_LONG_CLIP);
}

static lv_obj_t *make_image(lv_obj_t *parent, const lv_img_dsc_t *source,
                            lv_coord_t x, lv_coord_t y)
{
    lv_obj_t *image = lv_img_create(parent);
    lv_img_set_src(image, source);
    lv_obj_set_pos(image, x, y);
    lv_obj_clear_flag(image, LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE);
    return image;
}

static lv_obj_t *make_rule(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                           lv_coord_t width, lv_coord_t height,
                           lv_color_t color, lv_opa_t opacity)
{
    lv_obj_t *rule = lv_obj_create(parent);
    lv_obj_remove_style_all(rule);
    lv_obj_set_pos(rule, x, y);
    lv_obj_set_size(rule, width, height);
    lv_obj_set_style_bg_color(rule, color, 0);
    lv_obj_set_style_bg_opa(rule, opacity, 0);
    return rule;
}

static lv_obj_t *make_bar(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                          lv_coord_t height, lv_color_t color)
{
    lv_obj_t *bar = lv_obj_create(parent);
    lv_obj_remove_style_all(bar);
    lv_obj_set_pos(bar, x, y);
    lv_obj_set_size(bar, UI_GRAPH_BAR_W, height);
    lv_obj_set_style_bg_color(bar, color, 0);
    lv_obj_set_style_bg_opa(bar, LV_OPA_COVER, 0);
    lv_obj_set_style_radius(bar, 3, 0);
    return bar;
}

static void set_status(codex_status_t status)
{
    const char *text = "IDLE";
    lv_color_t color = COLOR_AMBER;

    switch(status) {
        case CODEX_STATUS_RUNNING:
            text = "RUNNING";
            color = COLOR_GREEN;
            break;
        case CODEX_STATUS_WAITING:
            text = "WAITING";
            color = COLOR_AMBER;
            break;
        case CODEX_STATUS_SUCCESS:
            text = "COMPLETE";
            color = COLOR_GREEN;
            break;
        case CODEX_STATUS_ERROR:
            text = "ERROR";
            color = COLOR_RED;
            break;
        case CODEX_STATUS_OFFLINE:
            text = "OFFLINE";
            color = COLOR_RED;
            break;
        case CODEX_STATUS_IDLE:
        default:
            break;
    }

    lv_label_set_text(ui.status_text, text);
    lv_obj_set_style_text_color(ui.status_text, color, 0);
    lv_obj_set_style_img_recolor(ui.status_icon, color, 0);
    lv_obj_set_style_img_recolor_opa(ui.status_icon, LV_OPA_COVER, 0);
    ui.displayed_status = status;
}

static void push_history(uint8_t *history, uint8_t value)
{
    memmove(history, history + 1, HISTORY_POINTS - 1);
    history[HISTORY_POINTS - 1] = value;
}

static void update_graph(lv_obj_t **bars, const uint8_t *history, lv_coord_t bottom)
{
    for(size_t i = 0; i < HISTORY_POINTS; ++i) {
        lv_coord_t height = 3 + (history[i] * (UI_GRAPH_MAX_H - 3) / 100);
        lv_obj_set_y(bars[i], bottom - height);
        lv_obj_set_height(bars[i], height);
    }
}

static void format_elapsed(uint32_t seconds, char *output, size_t output_size)
{
    if(seconds < 3600) {
        snprintf(output, output_size, "%02lu:%02lu",
                 (unsigned long)(seconds / 60), (unsigned long)(seconds % 60));
    } else {
        uint32_t hours = seconds / 3600;
        if(hours > 99) {
            hours = 99;
        }
        snprintf(output, output_size, "%02lu:%02lu",
                 (unsigned long)hours, (unsigned long)((seconds / 60) % 60));
    }
}

static void apply_data(const dashboard_data_t *data)
{
    char value[20];

    lv_obj_set_style_text_font(ui.p_value,
                               data->p_core == 100 ? &lv_font_montserrat_20 : &lv_font_montserrat_28, 0);
    snprintf(value, sizeof(value), "%u%%", data->p_core);
    lv_label_set_text(ui.p_value, value);
    lv_obj_set_style_text_font(ui.e_value,
                               data->e_core == 100 ? &lv_font_montserrat_20 : &lv_font_montserrat_28, 0);
    snprintf(value, sizeof(value), "%u%%", data->e_core);
    lv_label_set_text(ui.e_value, value);

    snprintf(value, sizeof(value), "%.1fGB", data->memory_gb);
    lv_label_set_text(ui.memory_value, value);
    snprintf(value, sizeof(value), "%.1fGB", data->swap_gb);
    lv_label_set_text(ui.swap_value, value);

    lv_label_set_text(ui.task_text, data->task[0] ? data->task : "暂无 Codex 任务");
    lv_label_set_text(ui.stage_text, data->stage[0] ? data->stage : "就绪");
    format_elapsed(data->elapsed_seconds, value, sizeof(value));
    lv_label_set_text(ui.elapsed_text, value);

    push_history(ui.p_history, data->p_core);
    push_history(ui.e_history, data->e_core);
    update_graph(ui.p_bars, ui.p_history, UI_P_GRAPH_BOTTOM);
    update_graph(ui.e_bars, ui.e_history, UI_E_GRAPH_BOTTOM);
    set_status(data->codex_status);
}

static void dashboard_timer_cb(lv_timer_t *timer)
{
    (void)timer;
    dashboard_data_t data;

    while(ui.data_queue != NULL && xQueueReceive(ui.data_queue, &data, 0) == pdTRUE) {
        apply_data(&data);
        ui.last_packet_tick = xTaskGetTickCount();
        ui.has_packet = true;
    }

    if(ui.has_packet && ui.displayed_status != CODEX_STATUS_OFFLINE &&
       (xTaskGetTickCount() - ui.last_packet_tick) > pdMS_TO_TICKS(DATA_TIMEOUT_MS)) {
        set_status(CODEX_STATUS_OFFLINE);
        lv_label_set_text(ui.stage_text, "串口断开");
    }
}

void dashboard_create(QueueHandle_t data_queue)
{
    memset(&ui, 0, sizeof(ui));
    ui.data_queue = data_queue;

    lv_obj_t *screen = lv_scr_act();
    lv_obj_clear_flag(screen, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_style_bg_color(screen, lv_color_black(), 0);
    lv_obj_set_style_pad_all(screen, 0, 0);

    make_image(screen, &dashboard_background, 0, 0);
    make_image(screen, &dashboard_icon_p_core, UI_ICON_P_CORE_X, UI_ICON_P_CORE_Y);
    make_image(screen, &dashboard_icon_e_core, UI_ICON_E_CORE_X, UI_ICON_E_CORE_Y);
    make_image(screen, &dashboard_icon_memory, UI_ICON_MEMORY_X, UI_ICON_MEMORY_Y);
    make_image(screen, &dashboard_icon_swap, UI_ICON_SWAP_X, UI_ICON_SWAP_Y);
    make_image(screen, &dashboard_icon_task, UI_ICON_TASK_X, UI_ICON_TASK_Y);
    make_image(screen, &dashboard_icon_clock, UI_ICON_CLOCK_X, UI_ICON_CLOCK_Y);
    make_image(screen, &dashboard_icon_activity, UI_ICON_ACTIVITY_X, UI_ICON_ACTIVITY_Y);
    ui.status_icon = make_image(screen, &dashboard_icon_status,
                                UI_ICON_STATUS_X, UI_ICON_STATUS_Y);

    lv_obj_t *p_title = make_label(screen, "P-CORE", &lv_font_montserrat_16,
                                   COLOR_WHITE, UI_P_TITLE_X, UI_P_TITLE_Y,
                                   UI_P_TITLE_W, LV_TEXT_ALIGN_LEFT);
    keep_label_on_one_line(p_title, 20);
    ui.p_value = make_label(screen, "--%", &lv_font_montserrat_28, COLOR_BLUE,
                            UI_P_VALUE_X, UI_P_VALUE_Y, UI_P_VALUE_W,
                            LV_TEXT_ALIGN_LEFT);
    keep_label_on_one_line(ui.p_value, 34);
    lv_obj_t *e_title = make_label(screen, "E-CORE", &lv_font_montserrat_16,
                                   COLOR_WHITE, UI_E_TITLE_X, UI_E_TITLE_Y,
                                   UI_E_TITLE_W, LV_TEXT_ALIGN_LEFT);
    keep_label_on_one_line(e_title, 20);
    ui.e_value = make_label(screen, "--%", &lv_font_montserrat_28, COLOR_GREEN,
                            UI_E_VALUE_X, UI_E_VALUE_Y, UI_E_VALUE_W,
                            LV_TEXT_ALIGN_LEFT);
    keep_label_on_one_line(ui.e_value, 34);

    lv_coord_t graph_width = (HISTORY_POINTS - 1) * UI_GRAPH_STEP + UI_GRAPH_BAR_W;
    for(size_t level = 0; level < 3; ++level) {
        lv_coord_t offset = (lv_coord_t)level * (UI_GRAPH_MAX_H / 2);
        make_rule(screen, UI_GRAPH_X, UI_P_GRAPH_BOTTOM - UI_GRAPH_MAX_H + offset,
                  graph_width, 1, COLOR_BLUE, LV_OPA_20);
        make_rule(screen, UI_GRAPH_X, UI_E_GRAPH_BOTTOM - UI_GRAPH_MAX_H + offset,
                  graph_width, 1, COLOR_GREEN, LV_OPA_20);
    }

    for(size_t i = 0; i < HISTORY_POINTS; ++i) {
        lv_coord_t x = UI_GRAPH_X + (lv_coord_t)i * UI_GRAPH_STEP;
        lv_obj_t *p_track = make_bar(screen, x,
                                     UI_P_GRAPH_BOTTOM - UI_GRAPH_MAX_H,
                                     UI_GRAPH_MAX_H, COLOR_BLUE);
        lv_obj_set_style_bg_opa(p_track, LV_OPA_20, 0);
        ui.p_bars[i] = make_bar(screen, x, UI_P_GRAPH_BOTTOM - 3, 3, COLOR_BLUE);
        lv_obj_t *e_track = make_bar(screen, x,
                                     UI_E_GRAPH_BOTTOM - UI_GRAPH_MAX_H,
                                     UI_GRAPH_MAX_H, COLOR_GREEN);
        lv_obj_set_style_bg_opa(e_track, LV_OPA_20, 0);
        ui.e_bars[i] = make_bar(screen, x, UI_E_GRAPH_BOTTOM - 3, 3, COLOR_GREEN);
    }

    make_label(screen, "100%", &lv_font_montserrat_12, COLOR_WHITE,
               UI_AXIS_X, UI_P_AXIS_100_Y, UI_AXIS_W, LV_TEXT_ALIGN_RIGHT);
    make_label(screen, "50%", &lv_font_montserrat_12, COLOR_WHITE,
               UI_AXIS_X, UI_P_AXIS_50_Y, UI_AXIS_W, LV_TEXT_ALIGN_RIGHT);
    make_label(screen, "0%", &lv_font_montserrat_12, COLOR_WHITE,
               UI_AXIS_X, UI_P_AXIS_0_Y, UI_AXIS_W, LV_TEXT_ALIGN_RIGHT);
    make_label(screen, "100%", &lv_font_montserrat_12, COLOR_WHITE,
               UI_AXIS_X, UI_E_AXIS_100_Y, UI_AXIS_W, LV_TEXT_ALIGN_RIGHT);
    make_label(screen, "50%", &lv_font_montserrat_12, COLOR_WHITE,
               UI_AXIS_X, UI_E_AXIS_50_Y, UI_AXIS_W, LV_TEXT_ALIGN_RIGHT);
    make_label(screen, "0%", &lv_font_montserrat_12, COLOR_WHITE,
               UI_AXIS_X, UI_E_AXIS_0_Y, UI_AXIS_W, LV_TEXT_ALIGN_RIGHT);
    make_rule(screen, UI_DIVIDER_X, UI_P_DIVIDER_Y, UI_DIVIDER_W, 1,
              COLOR_MUTED, LV_OPA_20);
    make_rule(screen, UI_DIVIDER_X, UI_E_DIVIDER_Y, UI_DIVIDER_W, 1,
              COLOR_MUTED, LV_OPA_20);

    make_label(screen, "MEM", &lv_font_montserrat_14, COLOR_WHITE,
               UI_MEMORY_TITLE_X, UI_MEMORY_TITLE_Y, 64, LV_TEXT_ALIGN_LEFT);
    ui.memory_value = make_label(screen, "--.-GB", &lv_font_montserrat_20,
                                 COLOR_BLUE, UI_MEMORY_VALUE_X, UI_MEMORY_VALUE_Y,
                                 UI_MEMORY_VALUE_W, LV_TEXT_ALIGN_CENTER);
    keep_label_on_one_line(ui.memory_value, 34);
    make_label(screen, "USED RAM", &lv_font_montserrat_12, COLOR_MUTED,
               UI_MEMORY_SUBTITLE_X, UI_MEMORY_SUBTITLE_Y, 76, LV_TEXT_ALIGN_LEFT);

    make_label(screen, "SWAP", &lv_font_montserrat_14, COLOR_WHITE,
               UI_SWAP_TITLE_X, UI_SWAP_TITLE_Y, 64, LV_TEXT_ALIGN_LEFT);
    ui.swap_value = make_label(screen, "--.-GB", &lv_font_montserrat_20,
                               COLOR_PURPLE, UI_SWAP_VALUE_X, UI_SWAP_VALUE_Y,
                               UI_SWAP_VALUE_W, LV_TEXT_ALIGN_CENTER);
    keep_label_on_one_line(ui.swap_value, 34);
    make_label(screen, "USED SWAP", &lv_font_montserrat_12, COLOR_MUTED,
               UI_SWAP_SUBTITLE_X, UI_SWAP_SUBTITLE_Y, 78, LV_TEXT_ALIGN_LEFT);

    ui.status_text = make_label(screen, "OFFLINE", &lv_font_montserrat_20,
                                COLOR_RED, UI_STATUS_TEXT_X, UI_STATUS_TEXT_Y,
                                UI_STATUS_TEXT_W, LV_TEXT_ALIGN_LEFT);
    keep_label_on_one_line(ui.status_text, 27);
    make_label(screen, "CODEX STATUS", &lv_font_montserrat_12, COLOR_MUTED,
               UI_STATUS_SUBTITLE_X, UI_STATUS_SUBTITLE_Y, 104, LV_TEXT_ALIGN_LEFT);
    ui.task_text = make_label(screen, "等待主机数据", &dashboard_font_zh,
                              COLOR_WHITE, UI_TASK_TEXT_X, UI_TASK_TEXT_Y,
                              UI_TASK_TEXT_W, LV_TEXT_ALIGN_LEFT);
    lv_obj_set_height(ui.task_text, UI_TASK_TEXT_H);
    lv_label_set_long_mode(ui.task_text, LV_LABEL_LONG_DOT);

    ui.elapsed_text = make_label(screen, "00:00", &lv_font_montserrat_28,
                                 COLOR_WHITE, UI_ELAPSED_X, UI_ELAPSED_Y,
                                 UI_ELAPSED_W, LV_TEXT_ALIGN_LEFT);
    keep_label_on_one_line(ui.elapsed_text, 34);
    make_label(screen, "ELAPSED", &lv_font_montserrat_12, COLOR_MUTED,
               UI_ELAPSED_LABEL_X, UI_ELAPSED_LABEL_Y, 78, LV_TEXT_ALIGN_LEFT);
    make_rule(screen, UI_FOOTER_DIVIDER_X, UI_FOOTER_DIVIDER_Y, 1,
              UI_FOOTER_DIVIDER_H, COLOR_MUTED, LV_OPA_20);
    ui.stage_text = make_label(screen, "串口断开", &dashboard_font_zh,
                               COLOR_WHITE, UI_STAGE_X, UI_STAGE_Y,
                               UI_STAGE_W, LV_TEXT_ALIGN_LEFT);
    lv_obj_set_height(ui.stage_text, UI_STAGE_H);
    lv_label_set_long_mode(ui.stage_text, LV_LABEL_LONG_WRAP);
    make_label(screen, "当前阶段", &dashboard_font_zh, COLOR_MUTED,
               UI_STAGE_LABEL_X, UI_STAGE_LABEL_Y, UI_STAGE_W, LV_TEXT_ALIGN_LEFT);

    set_status(CODEX_STATUS_OFFLINE);
    lv_timer_create(dashboard_timer_cb, 200, NULL);
}
