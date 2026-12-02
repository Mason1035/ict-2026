idf_component_register(SRCS "app_main.cpp" INCLUDE_DIRS "."
    PRIV_REQUIRES node_reliability node_board node_runtime esp_app_format esp_system esp_psram)
