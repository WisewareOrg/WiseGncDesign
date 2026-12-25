# `_sim_task`, the extension sim_task_test.py holds SimTask to its header through, built beside this file, on the
# platform the deployment's extension chooses. Its half that meets F´ builds without RTTI, as F´ does, and with
# exceptions, as the pins do.
add_library(wise_sim_task_pins STATIC "${CMAKE_CURRENT_LIST_DIR}/SimTaskPins.cpp")
target_link_libraries(wise_sim_task_pins PRIVATE Os_Task_Sim Os Fw_Types)
target_include_directories(wise_sim_task_pins PRIVATE "${FPRIME_PROJECT_ROOT}")
target_compile_options(wise_sim_task_pins PRIVATE -fexceptions)
pybind11_add_module(_sim_task "${CMAKE_CURRENT_LIST_DIR}/SimTaskModule.cpp")
target_link_libraries(_sim_task PRIVATE wise_sim_task_pins Fw_Types)
target_include_directories(_sim_task PRIVATE "${FPRIME_PROJECT_ROOT}")
fprime_target_implementations(_sim_task Os_Task_Sim Os_RawTime_Stub)
set_target_properties(_sim_task PROPERTIES LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_LIST_DIR}")
wise_extension_stub(_sim_task "${CMAKE_CURRENT_LIST_DIR}")

# The measured run's coverage helper, preloaded by `just cpp-test`; libgcov comes from the pinned gcc the configure
# holds the build to, so its version is the extensions'.
add_library(wise_dump_coverage_on_abort SHARED "${CMAKE_CURRENT_LIST_DIR}/dump_coverage_on_abort.c")
target_link_libraries(wise_dump_coverage_on_abort PRIVATE gcov)
set_target_properties(wise_dump_coverage_on_abort PROPERTIES
    LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}" OUTPUT_NAME dump_coverage_on_abort)
