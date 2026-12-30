# `_sim_task`, the extension sim_task_test.py holds SimTask to its header through, and `_cooperative`, the one
# cooperative_test.py holds Sim::Cooperative through, built beside this file, `_sim_task` on the platform the
# deployment's extension chooses. Their halves that meet F´ build without RTTI, as F´ does, and with exceptions, as the
# pins do.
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

# `_cooperative`, the extension cooperative_test.py holds Sim::Cooperative's queue bound through, built from the
# deployment's own fsw_fprime_platform. Its half that meets F´ builds as `_sim_task`'s does.
add_library(wise_cooperative_pins STATIC "${CMAKE_CURRENT_LIST_DIR}/CooperativePins.cpp")
target_link_libraries(wise_cooperative_pins PRIVATE fsw_fprime_platform Os Fw_Types)
target_include_directories(wise_cooperative_pins PRIVATE "${FPRIME_PROJECT_ROOT}")
target_compile_options(wise_cooperative_pins PRIVATE -fexceptions)
pybind11_add_module(_cooperative "${CMAKE_CURRENT_LIST_DIR}/CooperativeModule.cpp")
target_link_libraries(_cooperative PRIVATE wise_cooperative_pins Fw_Types)
target_include_directories(_cooperative PRIVATE "${FPRIME_PROJECT_ROOT}")
fprime_target_implementations(_cooperative Os_Task_Sim Os_RawTime_Stub)
set_target_properties(_cooperative PROPERTIES LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_LIST_DIR}")
wise_extension_stub(_cooperative "${CMAKE_CURRENT_LIST_DIR}")
