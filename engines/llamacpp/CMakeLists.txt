cmake_minimum_required(VERSION 3.14)
project(blin_shard C CXX)

# llama.cpp, pinned and patched by scripts/build_engine.sh, built as a static sub-project
set(LLAMA_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../vendor/llama.cpp" CACHE PATH "patched llama.cpp checkout")
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TOOLS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(LLAMA_CURL OFF CACHE BOOL "" FORCE)
add_subdirectory(${LLAMA_DIR} llama.cpp EXCLUDE_FROM_ALL)
# the cut of any model in two: called by the patched llama.cpp, and made of its internals
target_sources(llama PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/llama-blin.cpp")
target_include_directories(llama PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")

add_library(blin-engine STATIC blin_engine.cpp)
target_compile_features(blin-engine PRIVATE cxx_std_17)
target_link_libraries(blin-engine PRIVATE llama)

add_executable(blin-shard EXCLUDE_FROM_ALL blin_shard.cpp)
target_link_libraries(blin-shard PRIVATE blin-engine)
