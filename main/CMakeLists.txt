idf_component_register(
    SRC_DIRS 
        "." 
        "APP" 
    INCLUDE_DIRS 
        "."
        "APP"
    REQUIRES
        BSP
        esp_driver_uart
        esp_timer
        json
        nvs_flash
    EMBED_FILES
        "assets/dashboard_generated/dashboard_background.rgb565"
        "assets/dashboard_generated/dashboard_icon_p_core.rgb565a8"
        "assets/dashboard_generated/dashboard_icon_e_core.rgb565a8"
        "assets/dashboard_generated/dashboard_icon_memory.rgb565a8"
        "assets/dashboard_generated/dashboard_icon_swap.rgb565a8"
        "assets/dashboard_generated/dashboard_icon_status.rgb565a8"
        "assets/dashboard_generated/dashboard_icon_task.rgb565a8"
        "assets/dashboard_generated/dashboard_icon_clock.rgb565a8"
        "assets/dashboard_generated/dashboard_icon_activity.rgb565a8" )

