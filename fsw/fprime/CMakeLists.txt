####
# WiseFsw: the F´ flight software, built as a Python extension the simulation runs in its own process.
# The project root is the repository root (settings.ini), so components live beside the algorithms they port.
####
cmake_minimum_required(VERSION 3.24)
project(WiseFsw C CXX)

include("${CMAKE_CURRENT_LIST_DIR}/lib/fprime/cmake/FPrime.cmake")
# The compiler is the gcc mise.toml pins, read from it; a change to mise.toml reconfigures.
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${FPRIME_PROJECT_ROOT}/mise.toml")
file(STRINGS "${FPRIME_PROJECT_ROOT}/mise.toml" WISE_GXX REGEX "^\"conda:gxx\" = ")
string(REGEX MATCH "[0-9]+\\.[0-9]+\\.[0-9]+" WISE_GXX "${WISE_GXX}")
if (NOT WISE_GXX)
    message(FATAL_ERROR "mise.toml has no line of the form `\"conda:gxx\" = \"X.Y.Z\"`, which this check reads the pinned gcc from.")
endif ()
foreach (WISE_LANGUAGE C CXX)
    execute_process(COMMAND "${CMAKE_${WISE_LANGUAGE}_COMPILER}" --version
        OUTPUT_VARIABLE WISE_${WISE_LANGUAGE}_VERSION_OUTPUT ERROR_QUIET)
    string(REGEX MATCH "^[^\n]*" WISE_${WISE_LANGUAGE}_VERSION_LINE "${WISE_${WISE_LANGUAGE}_VERSION_OUTPUT}")
endforeach ()
if (NOT (CMAKE_C_COMPILER_ID STREQUAL "GNU" AND CMAKE_CXX_COMPILER_ID STREQUAL "GNU"
        AND CMAKE_C_COMPILER_VERSION VERSION_EQUAL WISE_GXX AND CMAKE_CXX_COMPILER_VERSION VERSION_EQUAL WISE_GXX
        AND WISE_C_VERSION_LINE MATCHES "conda-forge gcc ${WISE_GXX}" AND WISE_CXX_VERSION_LINE MATCHES "conda-forge gcc ${WISE_GXX}"))
    message(FATAL_ERROR "mise.toml pins gcc ${WISE_GXX} from conda-forge; "
        "C is ${CMAKE_C_COMPILER_ID} ${CMAKE_C_COMPILER_VERSION} (${WISE_C_VERSION_LINE}), "
        "C++ is ${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION} (${WISE_CXX_VERSION_LINE}). "
        "Build from scratch with `just pinned` or `just local`.")
endif ()
# Every module links into one Python extension, so all of it is position independent.
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
# F´'s own warning set, as errors, over everything compiled; the flight C++ has no exceptions and no RTTI.
fprime_add_validation_flags()
add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:-fno-exceptions;-fno-rtti>")
fprime_setup_included_code()
add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/config-overrides")
# F´'s headers are system headers to what is written and generated here.
include_directories(SYSTEM "${CMAKE_CURRENT_LIST_DIR}/lib/fprime" "${CMAKE_BINARY_DIR}/F-Prime")

# Eigen, header-only, fetched by git tag into lib/, outside the build cache, so a regenerated cache keeps it.
include(FetchContent)
set(FETCHCONTENT_BASE_DIR "${CMAKE_CURRENT_LIST_DIR}/lib/fetchcontent")
FetchContent_Declare(eigen
    GIT_REPOSITORY https://gitlab.com/libeigen/eigen.git
    GIT_TAG 5.0.1
    GIT_SHALLOW TRUE
    SOURCE_SUBDIR do-not-add-eigen-build)
FetchContent_MakeAvailable(eigen)
add_library(wise_eigen INTERFACE)
target_include_directories(wise_eigen SYSTEM INTERFACE "${eigen_SOURCE_DIR}")

add_fprime_subdirectory("${FPRIME_PROJECT_ROOT}/fsw/fpp/interfaces")
add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/platform")
add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/cdh")
add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/rio")
# Every algorithm with an F´ component: the directories under algorithms/ with a CMakeLists.txt.
file(GLOB WISE_ALGORITHMS CONFIGURE_DEPENDS "${FPRIME_PROJECT_ROOT}/algorithms/*/CMakeLists.txt")
foreach (WISE_ALGORITHM IN LISTS WISE_ALGORITHMS)
    get_filename_component(WISE_ALGORITHM_DIR "${WISE_ALGORITHM}" DIRECTORY)
    add_fprime_subdirectory("${WISE_ALGORITHM_DIR}")
endforeach ()
# Everything the deployment's render reads, so an edit to one reruns it: every algorithm's FPP, an
# F´ component or not, the contracts' FPP and lists, the template and the renderer, its tests aside.
# The render rewrites a deployment topology only when its text changes.
file(GLOB WISE_RENDER_INPUTS CONFIGURE_DEPENDS
    "${FPRIME_PROJECT_ROOT}/algorithms/*/*.fpp"
    "${FPRIME_PROJECT_ROOT}/fsw/fpp/gnc/*.fpp"
    "${FPRIME_PROJECT_ROOT}/fsw/fpp/interfaces/*.fpp"
    "${FPRIME_PROJECT_ROOT}/fsw/mock/*.fpp"
    "${FPRIME_PROJECT_ROOT}/fsw/mock/*/*.fpp"
    "${FPRIME_PROJECT_ROOT}/fsw/mock/__init__.py"
    "${FPRIME_PROJECT_ROOT}/fsw/codegen/*.py"
    "${CMAKE_CURRENT_LIST_DIR}/deployment/Fsw.fpp.in")
list(FILTER WISE_RENDER_INPUTS EXCLUDE REGEX "_test\\.py$")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${WISE_RENDER_INPUTS})
# The test mocks' F´ components: MockGnc.Actuator, which the test mock configuration MockActuation flies, and
# MockGnc.Reposter, which MockReposting flies.
add_fprime_subdirectory("${FPRIME_PROJECT_ROOT}/fsw/mock/actuator")
add_fprime_subdirectory("${FPRIME_PROJECT_ROOT}/fsw/mock/reposter")
# pybind11, for the hand-written module that hosts each configuration's deployment in the
# simulation's process, and `_wise_fsw`, the target building every configuration's extension and
# dictionary. The F´ sub-builds only gather model information and compile nothing.
if (NOT DEFINED FPRIME_SUB_BUILD_TARGETS)
    set(PYBIND11_FINDPYTHON ON)
    execute_process(COMMAND "${Python_EXECUTABLE}" -m pybind11 --cmakedir
        OUTPUT_VARIABLE WISE_PYBIND11_CMAKEDIR OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)
    find_package(pybind11 CONFIG REQUIRED PATHS "${WISE_PYBIND11_CMAKEDIR}")
    # pybind11 needs both.
    set_property(TARGET pybind11::pybind11 APPEND PROPERTY INTERFACE_COMPILE_OPTIONS -fexceptions -frtti)
    add_custom_target(_wise_fsw)
    # Writes the type stub of the extension `NAME`, built into DIRECTORY, beside it, as the target `NAME_stub` that
    # `_wise_fsw` builds; stubgen's exit code fails the build, which it does not by default.
    function(wise_extension_stub NAME DIRECTORY)
        add_custom_command(
            OUTPUT "${DIRECTORY}/${NAME}.pyi"
            COMMAND "${CMAKE_COMMAND}" -E env "PYTHONPATH=${DIRECTORY}" "LD_PRELOAD=$ENV{WISE_PRELOAD}"
                "${Python_EXECUTABLE}" -m pybind11_stubgen "${NAME}" --exit-code -o "${DIRECTORY}"
            DEPENDS "$<TARGET_FILE:${NAME}>"
            COMMENT "Stubbing ${NAME}")
        add_custom_target("${NAME}_stub" DEPENDS "${DIRECTORY}/${NAME}.pyi")
        add_dependencies(_wise_fsw "${NAME}" "${NAME}_stub")
    endfunction()
    # Every algorithm utility with C++: the directories under algorithms/utils/ with a CMakeLists.txt,
    # each building `_<name>`, the extension its tests reach the C++ through.
    file(GLOB WISE_UTILITIES CONFIGURE_DEPENDS "${FPRIME_PROJECT_ROOT}/algorithms/utils/*/CMakeLists.txt")
    foreach (WISE_UTILITY IN LISTS WISE_UTILITIES)
        get_filename_component(WISE_UTILITY_DIR "${WISE_UTILITY}" DIRECTORY)
        get_filename_component(WISE_UTILITY_NAME "${WISE_UTILITY_DIR}" NAME)
        add_subdirectory("${WISE_UTILITY_DIR}" "${CMAKE_CURRENT_BINARY_DIR}/utils/${WISE_UTILITY_NAME}")
        wise_extension_stub("_${WISE_UTILITY_NAME}" "${WISE_UTILITY_DIR}")
    endforeach ()
    # The test extension `_sim_task`, and the measured run's coverage helper, which `_wise_fsw` does not build.
    add_subdirectory("${CMAKE_CURRENT_LIST_DIR}/testing" "${CMAKE_CURRENT_BINARY_DIR}/testing")
    # The stub of `fsw.codegen.fpp_types`, which a type checker cannot read from the module's imports.
    add_custom_command(
        OUTPUT "${FPRIME_PROJECT_ROOT}/fsw/codegen/fpp_types.pyi"
        COMMAND "${Python_EXECUTABLE}" -m fsw.codegen.fpp_types_stub
        WORKING_DIRECTORY "${FPRIME_PROJECT_ROOT}"
        DEPENDS ${WISE_RENDER_INPUTS}
        COMMENT "Stubbing fsw.codegen.fpp_types")
    add_custom_target(wise_fpp_types_stub DEPENDS "${FPRIME_PROJECT_ROOT}/fsw/codegen/fpp_types.pyi")
    add_dependencies(_wise_fsw wise_fpp_types_stub)
endif()
add_fprime_subdirectory("${CMAKE_CURRENT_LIST_DIR}/deployment")

# Every C++ source but F´'s own, its autocoder's `*Ac.cpp` and the F´ sources the build fetches is held to more than
# F´'s set, a new generator's output included, and takes back the -Wvla F´ turns off for everyone.
# wise-ci's measured run hands every unit the warning set and -Werror through the environment. The sources that are not
# written here, F´'s and its autocoder's, still warn and are not errors; the written ones fail on any warning.
if ("$ENV{CXXFLAGS}" MATCHES "-Werror")
    set(WISE_ENV_WERROR TRUE)
endif ()
set(WISE_WRITTEN_OPTIONS -Wfloat-equal -Wduplicated-cond -Wduplicated-branches -Wlogical-op -Wvla)
function(wise_written_options DIRECTORY)
    get_property(TARGETS DIRECTORY "${DIRECTORY}" PROPERTY BUILDSYSTEM_TARGETS)
    foreach (TARGET IN LISTS TARGETS)
        get_target_property(SOURCES "${TARGET}" SOURCES)
        foreach (SOURCE IN LISTS SOURCES)
            cmake_path(ABSOLUTE_PATH SOURCE BASE_DIRECTORY "${DIRECTORY}")
            set(FRAMEWORK FALSE)
            foreach (ROOT IN ITEMS "${FPRIME_FRAMEWORK_PATH}" "${CMAKE_BINARY_DIR}/F-Prime" "${CMAKE_BINARY_DIR}/versions")
                cmake_path(IS_PREFIX ROOT "${SOURCE}" UNDER_ROOT)
                if (UNDER_ROOT)
                    set(FRAMEWORK TRUE)
                endif ()
            endforeach ()
            if (SOURCE MATCHES "\\.cpp$" AND NOT SOURCE MATCHES "Ac\\.cpp$" AND NOT FRAMEWORK)
                set_source_files_properties("${SOURCE}" TARGET_DIRECTORY "${TARGET}"
                    PROPERTIES COMPILE_OPTIONS "${WISE_WRITTEN_OPTIONS}")
            endif ()
            # Only sources this repository does not track, as CXX-4 judges a warning located in a tracked file: F´'s
            # clone, a git repository of its own, and the build tree's F´ sources and autocoded `*Ac.cpp`.
            set(UNTRACKED "${FRAMEWORK}")
            cmake_path(IS_PREFIX CMAKE_BINARY_DIR "${SOURCE}" IN_BUILD)
            if (IN_BUILD AND SOURCE MATCHES "Ac\\.cpp$")
                set(UNTRACKED TRUE)
            endif ()
            if (WISE_ENV_WERROR AND SOURCE MATCHES "\\.cpp$" AND UNTRACKED)
                set_source_files_properties("${SOURCE}" TARGET_DIRECTORY "${TARGET}"
                    PROPERTIES COMPILE_OPTIONS "-Wno-error")
            endif ()
        endforeach ()
    endforeach ()
    get_property(CHILDREN DIRECTORY "${DIRECTORY}" PROPERTY SUBDIRECTORIES)
    foreach (CHILD IN LISTS CHILDREN)
        wise_written_options("${CHILD}")
    endforeach ()
endfunction()
wise_written_options("${CMAKE_CURRENT_SOURCE_DIR}")
