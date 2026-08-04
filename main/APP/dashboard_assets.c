#include "dashboard_assets.h"
#include "dashboard_layout.h"

extern const uint8_t dashboard_background_start[] asm("_binary_dashboard_background_rgb565_start");
extern const uint8_t dashboard_icon_p_core_start[] asm("_binary_dashboard_icon_p_core_rgb565a8_start");
extern const uint8_t dashboard_icon_e_core_start[] asm("_binary_dashboard_icon_e_core_rgb565a8_start");
extern const uint8_t dashboard_icon_memory_start[] asm("_binary_dashboard_icon_memory_rgb565a8_start");
extern const uint8_t dashboard_icon_swap_start[] asm("_binary_dashboard_icon_swap_rgb565a8_start");
extern const uint8_t dashboard_icon_status_start[] asm("_binary_dashboard_icon_status_rgb565a8_start");
extern const uint8_t dashboard_icon_task_start[] asm("_binary_dashboard_icon_task_rgb565a8_start");
extern const uint8_t dashboard_icon_clock_start[] asm("_binary_dashboard_icon_clock_rgb565a8_start");
extern const uint8_t dashboard_icon_activity_start[] asm("_binary_dashboard_icon_activity_rgb565a8_start");

#define IMAGE_DESCRIPTOR(name, source, width, height, color_format, bytes_per_pixel) \
    const lv_img_dsc_t name = {                                              \
        .header.always_zero = 0,                                             \
        .header.w = width,                                                   \
        .header.h = height,                                                  \
        .data_size = (width) * (height) * (bytes_per_pixel),                 \
        .header.cf = color_format,                                           \
        .data = source,                                                      \
    }

IMAGE_DESCRIPTOR(dashboard_background, dashboard_background_start,
                 UI_SCREEN_WIDTH, UI_SCREEN_HEIGHT, LV_IMG_CF_TRUE_COLOR, 2);
IMAGE_DESCRIPTOR(dashboard_icon_p_core, dashboard_icon_p_core_start,
                 UI_ICON_P_CORE_W, UI_ICON_P_CORE_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
IMAGE_DESCRIPTOR(dashboard_icon_e_core, dashboard_icon_e_core_start,
                 UI_ICON_E_CORE_W, UI_ICON_E_CORE_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
IMAGE_DESCRIPTOR(dashboard_icon_memory, dashboard_icon_memory_start,
                 UI_ICON_MEMORY_W, UI_ICON_MEMORY_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
IMAGE_DESCRIPTOR(dashboard_icon_swap, dashboard_icon_swap_start,
                 UI_ICON_SWAP_W, UI_ICON_SWAP_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
IMAGE_DESCRIPTOR(dashboard_icon_status, dashboard_icon_status_start,
                 UI_ICON_STATUS_W, UI_ICON_STATUS_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
IMAGE_DESCRIPTOR(dashboard_icon_task, dashboard_icon_task_start,
                 UI_ICON_TASK_W, UI_ICON_TASK_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
IMAGE_DESCRIPTOR(dashboard_icon_clock, dashboard_icon_clock_start,
                 UI_ICON_CLOCK_W, UI_ICON_CLOCK_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
IMAGE_DESCRIPTOR(dashboard_icon_activity, dashboard_icon_activity_start,
                 UI_ICON_ACTIVITY_W, UI_ICON_ACTIVITY_H, LV_IMG_CF_TRUE_COLOR_ALPHA, 3);
