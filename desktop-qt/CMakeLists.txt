cmake_minimum_required(VERSION 3.21)

project(NovuBuilder VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTOUIC ON)
set(CMAKE_AUTORCC ON)

find_package(Qt6 REQUIRED COMPONENTS Widgets Network)

qt_standard_project_setup()

# Cte verzi z version.json a generuje version.hpp z template
add_custom_target(read_version
    COMMAND ${CMAKE_COMMAND}
        -DVERSION_FILE=${CMAKE_SOURCE_DIR}/version.json
        -DTEMPLATE_FILE=${CMAKE_SOURCE_DIR}/src/core/version.hpp.in
        -DOUTPUT_FILE=${CMAKE_SOURCE_DIR}/src/core/version.hpp
        -P ${CMAKE_SOURCE_DIR}/cmake/read_version.cmake
    COMMENT "[version] Reading version from version.json..."
)

qt_add_executable(NovuBuilder
    src/main.cpp
    src/mainwindow.cpp
    src/mainwindow.h
    src/core/version_loader.cpp
    src/core/version_loader.hpp
    src/views/loginview.cpp
    src/views/loginview.h
    src/views/dashboardview.cpp
    src/views/dashboardview.h
    src/views/caselistview.cpp
    src/views/caselistview.h
    src/views/casedetailview.cpp
    src/views/casedetailview.h
    src/views/newcaseview.cpp
    src/views/newcaseview.h
    src/views/casebrowserview.cpp
    src/views/casebrowserview.h
    src/views/adminpanelview.cpp
    src/views/adminpanelview.h
    src/viewmodels/loginviewmodel.cpp
    src/viewmodels/loginviewmodel.h
    src/viewmodels/dashboardviewmodel.cpp
    src/viewmodels/dashboardviewmodel.h
    src/viewmodels/caselistviewmodel.cpp
    src/viewmodels/caselistviewmodel.h
    src/viewmodels/casedetailviewmodel.cpp
    src/viewmodels/casedetailviewmodel.h
    src/services/apiservice.cpp
    src/services/apiservice.h
    src/services/sessionservice.cpp
    src/services/sessionservice.h
    src/dto/adminjobdto.h
    src/dto/adminuserdto.h
    src/dto/auditlogdto.h
    src/dto/casedto.h
    src/dto/companydto.h
    src/dto/exportdto.h
    src/dto/imagedto.h
    src/dto/impersonatedto.h
    src/dto/logindto.h
    src/dto/loginresultdto.h
    src/dto/proposaldraftpatchdto.h
    src/dto/uploadimagedto.h
    src/widgets/imageoverlaywidget.cpp
    src/widgets/imageoverlaywidget.h
    src/views/serversetupdialog.cpp
    src/views/serversetupdialog.h
)

add_dependencies(NovuBuilder read_version)

target_include_directories(NovuBuilder PRIVATE src)

target_link_libraries(NovuBuilder PRIVATE Qt6::Widgets Qt6::Network)

set_target_properties(NovuBuilder PROPERTIES
    WIN32_EXECUTABLE TRUE
)

# Zkopirovat version.json vedle exe
add_custom_command(TARGET NovuBuilder POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        "${CMAKE_SOURCE_DIR}/version.json"
        "$<TARGET_FILE_DIR:NovuBuilder>/version.json"
    COMMENT "[version] Deploying version.json next to NovuBuilder executable"
)

# Generovat install.manifest vedle exe
add_custom_command(TARGET NovuBuilder POST_BUILD
    COMMAND ${CMAKE_COMMAND}
        -DVERSION_FILE=${CMAKE_SOURCE_DIR}/version.json
        -DAPP_NAME=novu-builder-desktop
        -DOUTPUT_DIR=$<TARGET_FILE_DIR:NovuBuilder>
        -P ${CMAKE_SOURCE_DIR}/cmake/generate_install_manifest.cmake
    COMMENT "[manifest] Generating install.manifest next to NovuBuilder executable"
)
