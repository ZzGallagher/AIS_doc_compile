from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
REGISTRY = ROOT / "config/traceability/registry.jsonl"
TASK = ROOT / "config/software_interface_task.md"
PROCESS = ROOT / "process/IRS_requirements_atomic_rebuild"
INTERMEDIATE = PROCESS / "intermediate"
OUTPUT = ROOT / "config/IRS_requirements.md"


PARENTS = {
    "外部以太网通信接口": {
        "name": "AIS_IRS_EXTERNAL_ETHERNET_INTERFACE",
        "srs": [
            "AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION",
            "AIS_SRS_EXTERNAL_INTERFACE_DATA",
            "AIS_SRS_EXTERNAL_INTERFACE_PROTOCOL",
            "AIS_SRS_EXTERNAL_INTERFACE_BOUNDARY",
        ],
        "description": "本 IRS 父接口由上位机以太网接口相关 SRS 需求细化形成，保持上位机侧配套软件与 CSCI 之间既有的单个以太网物理通信边界。接口承载外部导航数据、发射开启或关闭指令、设备配置数据、有效 AIS 接收结果以及自检结果或异常状态信息；数据内容和交互规则遵循双方确认的软件接口协议，接口转换和链路衔接由串口转接板完成。",
        "type": "软件接口、外部通信接口",
        "source": "上位机侧配套软件",
        "receiver": "CSCI 板载软件及其通信数据接入与分发模块",
        "data": "外部导航数据、发射开启或关闭指令、设备配置数据、有效 AIS 接收结果、自检结果或异常状态信息；通信接口为既有的 1 个 10/100 Mbps 自适应以太网通信接口，导航数据接口兼容 NMEA-0183 通信协议，未规定的字段、端口、频率等内容为未规定。",
        "logic": "上位机侧配套软件与 CSCI 通过既有以太网接口双向交互，软件按数据用途接收、检查、分发和组织结果；以太网与 TTL 的接口转换和链路衔接由串口转接板完成。",
        "result": "有效输入到达相应处理模块，AIS 接收结果和需要上报的自检或异常状态沿既有链路返回上位机；无效输入不得直接形成业务结果或改变当前设备状态。",
    },
    "内部 TTL 通信接口": {
        "name": "AIS_IRS_INTERNAL_TTL_INTERFACE",
        "srs": ["AIS_SRS_INTERNAL_TTL_INTERFACE"],
        "description": "本 IRS 父接口由内部 TTL 通信接口 SRS 需求细化形成，保持 AIS 核心板板载软件与串口转接板之间的双向 TTL 通信边界。接口传递上位机业务数据、发射控制指令、设备配置数据、AIS 接收结果和自检状态信息，只描述软件可见的数据和状态传递，不扩展受控资料未规定的 TTL 报文字段、长度、速率或通信状态机。",
        "type": "软件接口、内部通信接口",
        "source": "串口转接板",
        "receiver": "AIS 核心板板载软件，或串口转接板",
        "data": "上位机业务数据、发射控制指令、设备配置数据、AIS 接收结果和自检状态信息；TTL 报文字段、长度、速率和通信状态机未规定。",
        "logic": "上位机输入经串口转接板转换后沿 TTL 链路进入板载软件，板载软件形成的 AIS 接收结果和自检状态沿相反方向返回串口转接板。",
        "result": "输入数据到达板载软件相应处理边界，输出结果和状态信息回到上位机通信链路。",
    },
    "软件模块间数据接口": {
        "name": "AIS_IRS_INTERNAL_MODULE_DATA_FLOW",
        "srs": ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW"],
        "description": "本 IRS 父接口由软件模块间数据接口 SRS 需求细化形成，保持通信数据接入与分发模块、导航数据与 AIS 发射处理模块、发射控制处理模块、设备配置处理模块、AIS 接收处理模块以及启动与自检处理模块之间的既有软件数据流向。接口按数据用途完成输入分发和结果汇聚，不新增资料未规定的接口函数、数据结构、消息字段、返回值或异常码。",
        "type": "软件接口、数据接口",
        "source": "通信数据接入与分发模块、AIS 接收处理模块、启动与自检处理模块",
        "receiver": "导航数据与 AIS 发射处理模块、发射控制处理模块、设备配置处理模块和上行通信链路",
        "data": "外部导航数据、发射开启或关闭指令、设备配置数据、标准 AIVDM 数据、自检结果或异常状态信息；未规定的接口函数、数据结构、字段和异常码为未规定。",
        "logic": "通信数据接入与分发模块依据数据用途将输入传递给相应处理模块，并将 AIS 接收处理模块和启动与自检处理模块形成的结果或状态汇聚至上行链路。",
        "result": "各类输入到达对应软件处理模块，标准 AIVDM 数据和需上报的状态信息进入上行通信链路。",
    },
    "射频处理边界接口": {
        "name": "AIS_IRS_INTERNAL_RF_BOUNDARY",
        "srs": ["AIS_SRS_INTERNAL_RF_BOUNDARY"],
        "description": "本 IRS 父接口由射频处理边界 SRS 需求细化形成，保持 AIS 接收处理模块、导航数据与 AIS 发射处理模块、发射控制处理模块与 AIS 核心板射频接收和发射部分之间的软件可见处理边界。软件处理经边界传递的 AIS 信息、发射处理结果和发射通道控制结果；AIS 天线、天线馈线、射频接口以及射频部分对物理射频信号的实际收发不属于本软件内部接口。",
        "type": "软件接口、软硬件处理边界接口",
        "source": "AIS 核心板射频接收部分、导航数据与 AIS 发射处理模块、发射控制处理模块",
        "receiver": "AIS 接收处理模块，或 AIS 核心板射频发射部分",
        "data": "AIS 信息、有效 AIS 发射处理结果和发射通道控制结果；物理射频信号及其实际收发过程不属于软件接口数据。",
        "logic": "AIS 接收处理模块参与 AIS 信息接收与解析处理，导航数据与 AIS 发射处理模块形成发射处理结果，发射控制处理模块形成发射通道控制结果并传递至射频发射部分。",
        "result": "AIS 接收信息进入接收处理链路，有效发射处理结果和发射通道控制结果到达射频发射部分；软件不替代射频硬件完成物理信号收发。",
    },
}


CHILDREN = [
    ("外部以太网通信接口", "AIS_UPPER_COMPUTER_PROTOCOL_INTERFACE", "AIS_IRS_EXTERNAL_ETHERNET_PROTOCOL", "上位机以太网通信协议接口", ["AIS_SRS_EXTERNAL_INTERFACE_PROTOCOL", "AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION"], "软件接口、外部通信接口", "上位机侧配套软件", "CSCI 通信数据接入与分发模块", "1 个 10/100 Mbps 自适应以太网通信接口；数据内容和交互规则遵循双方确认的软件接口协议；导航数据接口兼容 NMEA-0183 通信协议。", "软件通过既有以太网接口与上位机进行双向数据交互，未由资料规定的字段、报文状态机、端口、频率、缓存、重试、超时和错误码不在本阶段另行规定。", "双方按既有软件接口协议完成双向数据交互。"),
    ("外部以太网通信接口", "AIS_NAVIGATION_NMEA_INTERFACE", "AIS_IRS_EXTERNAL_NAVIGATION_INPUT", "外部导航数据输入接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_EXTERNAL_INTERFACE_PROTOCOL", "AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION", "AIS_SRS_NAVIGATION_DATA_RECEIVE", "AIS_SRS_NAVIGATION_PROTOCOL_COMPATIBILITY"], "软件接口、数据接口", "上位机侧配套软件", "通信数据接入与分发模块", "位置、航向等外部导航数据；导航数据接口兼容 NMEA-0183 通信协议，未规定的数据字段和传输参数为未规定。", "通信数据接入与分发模块接收外部导航数据，并将其作为外部导航信息传递给导航数据与 AIS 发射处理模块。", "外部导航数据到达相应处理模块并作为 AIS 发射处理输入。"),
    ("外部以太网通信接口", "AIS_UPPER_COMPUTER_DOWNLINK_INTERFACE", "AIS_IRS_EXTERNAL_TRANSMIT_CONTROL_INPUT", "发射控制指令输入接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION", "AIS_SRS_TRANSMIT_CONTROL_COMMAND_RECEIVE", "AIS_SRS_TRANSMIT_CONTROL_VALIDATION"], "软件接口、控制接口", "上位机侧配套软件", "通信数据接入与分发模块及发射控制处理模块", "发射开启或关闭指令；指令格式、端口、频率、缓存、重试、超时和错误码未规定。", "软件接收上位机下发的发射开启或关闭指令并将其传递给发射控制处理模块，发射控制处理模块对指令进行有效性检查。", "有效指令形成发射通道启停控制结果，无效指令不得直接改变当前设备状态。"),
    ("外部以太网通信接口", "AIS_UPPER_COMPUTER_DOWNLINK_INTERFACE", "AIS_IRS_EXTERNAL_CONFIGURATION_INPUT", "设备配置数据输入接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION", "AIS_SRS_CONFIGURATION_DATA_DELIVERY", "AIS_SRS_CONFIGURATION_DATA_RECEIVE"], "软件接口、数据接口", "上位机侧配套配置软件", "设备配置处理模块", "设备配置数据至少包括 IP 地址、名称等现有资料明确的配置内容；未规定的字段、格式和传输参数为未规定。", "软件接收上位机下发的设备配置数据，并沿既有以太网、串口转接板和 TTL 链路送入设备配置处理模块。", "配置数据到达设备配置处理模块，进入后续有效性检查和配置结果形成。"),
    ("外部以太网通信接口", "AIS_UPPER_COMPUTER_UPLINK_INTERFACE", "AIS_IRS_EXTERNAL_AIS_RESULT_OUTPUT", "AIS 接收结果输出接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION", "AIS_SRS_DOWNLINK_RESULT_TRANSFER", "AIS_SRS_AIVDM_UPLINK_REPORT", "AIS_SRS_AIVDM_RESULT_FORM"], "软件接口、数据接口", "AIS 接收处理模块和通信数据接入与分发模块", "上位机侧配套软件", "有效 AIS 接收结果，按现有资料形成标准 AIVDM 数据；未规定的字段、速率和其他传输参数为未规定。", "AIS 接收处理模块形成通过检查的标准 AIVDM 数据，通信数据接入与分发模块将其送入上行链路。", "有效 AIS 接收结果能够沿 TTL、串口转接板和以太网链路传递至上位机。"),
    ("外部以太网通信接口", "AIS_EXTERNAL_INPUT_VALIDATION_INTERFACE", "AIS_IRS_EXTERNAL_INPUT_VALIDATION", "外部输入有效性检查接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_EXTERNAL_INTERFACE_BOUNDARY", "AIS_SRS_EXTERNAL_INPUT_VALIDATION", "AIS_SRS_COMMUNICATION_INPUT_FILTER"], "软件接口、数据约束接口", "通信数据接入与分发模块", "导航数据、发射控制处理模块和设备配置处理模块", "外部导航数据、发射控制指令和设备配置数据；未规定的检验字段和错误码为未规定。", "外部输入进入相应业务处理前进行有效性检查，未通过检查的数据或指令不得用于形成相应业务结果或直接改变当前设备状态。", "有效输入进入相应业务处理，未通过检查的输入被隔离于相应业务处理之外。"),
    ("外部以太网通信接口", "AIS_CONFIGURATION_DATA_GENERATION_INTERFACE", "AIS_IRS_EXTERNAL_CONFIGURATION_GENERATION", "设备配置数据生成接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_CONFIGURATION_DATA_FORM", "AIS_SRS_CONFIGURATION_DATA_DELIVERY"], "软件接口、数据接口", "上位机侧配套配置软件", "CSCI 外部以太网接口", "IP 地址、名称等现有资料明确的设备配置数据；未规定的配置字段和参数为未规定。", "上位机侧配套配置软件形成设备配置数据，并按照双方确认的软件接口协议通过既有以太网链路下发。", "设备配置数据进入 CSCI 的外部数据接收链路。"),
    ("外部以太网通信接口", "AIS_CONFIGURATION_PROCESSING_INTERFACE", "AIS_IRS_EXTERNAL_CONFIGURATION_PROCESSING", "设备配置处理接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_CONFIGURATION_DATA_RECEIVE", "AIS_SRS_CONFIGURATION_DATA_VALIDATION", "AIS_SRS_CONFIGURATION_RESULT_FORM"], "软件接口、数据接口", "外部以太网、串口转接板和 TTL 链路", "设备配置处理模块", "IP 地址、名称等现有资料明确的配置内容；未规定的配置字段、格式和结果参数为未规定。", "设备配置处理模块接收配置数据，经既有链路传递后进行有效性检查，并对通过检查的配置数据形成相应设备配置结果。", "有效配置数据形成相应设备配置结果，结果用于既有设备配置处理。"),
    ("外部以太网通信接口", "AIS_CONFIGURATION_INVALID_DATA_INTERFACE", "AIS_IRS_EXTERNAL_CONFIGURATION_INVALID_DATA", "无效配置数据隔离接口", ["AIS_SRS_EXTERNAL_INTERFACE_DATA", "AIS_SRS_CONFIGURATION_DATA_VALIDATION", "AIS_SRS_CONFIGURATION_RESULT_FORM"], "软件接口、数据约束接口", "设备配置处理模块", "当前设备状态", "未通过有效性检查的设备配置数据；未规定的具体错误码和恢复机制为未规定。", "未通过有效性检查的配置数据不得形成用于改变当前设备状态的有效配置结果。", "无效配置数据不直接改变当前设备状态，既有状态保持不被其直接改变。"),
    ("外部以太网通信接口", "AIS_CONFIGURATION_REUSE_INTERFACE", "AIS_IRS_EXTERNAL_CONFIGURATION_REUSE", "配置接口复用边界", ["AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION", "AIS_SRS_EXTERNAL_INTERFACE_BOUNDARY", "AIS_SRS_CONFIGURATION_INTERFACE_REUSE"], "软件接口、边界约束接口", "上位机侧配套配置软件", "CSCI 板载软件和串口转接板", "设备配置数据沿既有上位机以太网通信链路传递；不新增独立外部配置接口。", "设备配置处理复用既有上位机通信链路和串口转接板，不绕过串口转接板直接与 AIS 核心板建立外部连接。", "配置数据使用既有接口完成传递，外部接口边界保持不变。"),
    ("内部 TTL 通信接口", "AIS_TTL_UPLINK_DATA_INTERFACE", "AIS_IRS_INTERNAL_TTL_UPLINK_DATA", "TTL 上行数据接口", ["AIS_SRS_INTERNAL_TTL_INTERFACE", "AIS_SRS_INTERNAL_TTL_COMMUNICATION"], "软件接口、内部通信接口", "串口转接板", "AIS 核心板板载软件", "外部导航数据、发射控制指令和设备配置数据；未规定的 TTL 报文字段、长度和速率为未规定。", "串口转接板将外部以太网数据转换后经 TTL 链路送入 AIS 核心板侧板载软件。", "上位机输入到达板载软件相应处理边界。"),
    ("内部 TTL 通信接口", "AIS_TTL_DOWNLINK_DATA_INTERFACE", "AIS_IRS_INTERNAL_TTL_DOWNLINK_DATA", "TTL 下行数据接口", ["AIS_SRS_INTERNAL_TTL_INTERFACE", "AIS_SRS_INTERNAL_TTL_COMMUNICATION", "AIS_SRS_DOWNLINK_RESULT_TRANSFER"], "软件接口、内部通信接口", "AIS 核心板侧板载软件", "串口转接板", "标准 AIVDM 数据、自检结果或异常状态信息；未规定的 TTL 报文字段、长度和速率为未规定。", "板载软件将 AIS 接收处理模块和启动与自检处理模块形成的结果或状态沿 TTL 链路输出至串口转接板。", "输出结果进入串口转接板并继续沿上位机通信链路传递。"),
    ("内部 TTL 通信接口", "AIS_SERIAL_ADAPTER_BOUNDARY_INTERFACE", "AIS_IRS_INTERNAL_TTL_SERIAL_ADAPTER_BOUNDARY", "串口转接板链路边界", ["AIS_SRS_INTERNAL_TTL_INTERFACE", "AIS_SRS_EXTERNAL_INTERFACE_BOUNDARY", "AIS_SRS_ETHERNET_INTERFACE_BOUNDARY"], "软件接口、软硬件边界接口", "串口转接板", "板载软件和上位机通信链路", "以太网与 TTL 之间的接口转换和链路衔接；未规定的电气转换参数为未规定。", "串口转接板完成以太网与 TTL 的接口转换和链路衔接，软件仅处理经接口传递的业务数据、状态信息和控制结果。", "板载软件不绕过串口转接板直接操作外部以太网接口。"),
    ("软件模块间数据接口", "AIS_NAVIGATION_ROUTING_INTERFACE", "AIS_IRS_MODULE_NAVIGATION_ROUTING", "导航数据模块路由接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_DATA_PURPOSE_IDENTIFICATION", "AIS_SRS_NAVIGATION_DATA_RECEIVE"], "软件接口、数据接口", "通信数据接入与分发模块", "导航数据与 AIS 发射处理模块", "位置、航向等外部导航数据。", "通信数据接入与分发模块依据数据用途将外部导航数据传递给导航数据与 AIS 发射处理模块。", "导航数据到达导航数据与 AIS 发射处理模块并作为其处理输入。"),
    ("软件模块间数据接口", "AIS_TRANSMIT_CONTROL_ROUTING_INTERFACE", "AIS_IRS_MODULE_TRANSMIT_CONTROL_ROUTING", "发射控制指令路由接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_DATA_PURPOSE_IDENTIFICATION", "AIS_SRS_TRANSMIT_CONTROL_COMMAND_RECEIVE"], "软件接口、控制接口", "通信数据接入与分发模块", "发射控制处理模块", "发射开启或关闭指令。", "通信数据接入与分发模块将接收的发射控制指令传递给发射控制处理模块。", "发射控制处理模块接收到对应控制指令并形成后续处理输入。"),
    ("软件模块间数据接口", "AIS_CONFIGURATION_ROUTING_INTERFACE", "AIS_IRS_MODULE_CONFIGURATION_ROUTING", "配置数据模块路由接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_DATA_PURPOSE_IDENTIFICATION", "AIS_SRS_CONFIGURATION_DATA_RECEIVE"], "软件接口、数据接口", "通信数据接入与分发模块", "设备配置处理模块", "IP 地址、名称等现有资料明确的设备配置数据。", "通信数据接入与分发模块将接收的设备配置数据传递给设备配置处理模块。", "设备配置处理模块接收到配置数据并进入配置处理链路。"),
    ("软件模块间数据接口", "AIS_AIVDM_DISTRIBUTION_INTERFACE", "AIS_IRS_MODULE_AIVDM_DISTRIBUTION", "AIVDM 数据上行分发接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_DOWNLINK_RESULT_TRANSFER", "AIS_SRS_AIVDM_UPLINK_REPORT", "AIS_SRS_AIVDM_RESULT_FORM"], "软件接口、数据接口", "AIS 接收处理模块", "通信数据接入与分发模块及上行通信链路", "通过检查的标准 AIVDM 数据。", "通信数据接入与分发模块接收 AIS 接收处理模块输出的标准 AIVDM 数据，并将其汇聚至上行链路。", "有效 AIVDM 数据进入上行通信链路并传递至上位机。"),
    ("软件模块间数据接口", "AIS_SELF_CHECK_STATUS_DISTRIBUTION_INTERFACE", "AIS_IRS_MODULE_SELF_CHECK_STATUS_DISTRIBUTION", "自检状态上行分发接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_SELF_CHECK_STATUS_REPORT", "AIS_SRS_DOWNLINK_RESULT_TRANSFER"], "软件接口、数据接口", "启动与自检处理模块", "通信数据接入与分发模块及上行通信链路", "自检结果或异常状态信息。", "通信数据接入与分发模块接收启动与自检处理模块输出的需通知上位机的状态信息，并将其送入上行链路。", "需上报的自检结果或异常状态信息沿既有链路传递至上位机。"),
    ("软件模块间数据接口", "AIS_STARTUP_SELF_CHECK_INTERFACE", "AIS_IRS_MODULE_STARTUP_SELF_CHECK", "启动与自检处理接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_SOFTWARE_AUTO_START", "AIS_SRS_STARTUP_SELF_CHECK"], "软件接口、状态接口", "设备上电和可检测的板卡、接口及通信状态", "启动与自检处理模块", "启动触发、可检测的板卡和接口状态以及通信状态；未规定的自检字段和错误码为未规定。", "设备获得工作电源后，板载软件从固化于板上 Flash 的软件内容自动加载并启动，启动与自检处理模块组织启动与自检处理。", "形成自检结果或异常状态信息并交给状态上行分发接口。"),
    ("软件模块间数据接口", "AIS_SELF_CHECK_STATUS_REPORT_INTERFACE", "AIS_IRS_MODULE_SELF_CHECK_STATUS_REPORT", "自检状态报告接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_SELF_CHECK_STATUS_REPORT", "AIS_SRS_DOWNLINK_RESULT_TRANSFER"], "软件接口、状态接口", "启动与自检处理模块", "通信数据接入与分发模块及上位机", "自检结果或异常状态信息。", "启动与自检处理模块将需通知上位机的自检结果或异常状态信息输出至通信数据接入与分发模块，并沿既有链路上报。", "上位机能够接收需要通知的自检结果或异常状态信息。"),
    ("软件模块间数据接口", "AIS_COMMUNICATION_RECOVERY_INTERFACE", "AIS_IRS_MODULE_COMMUNICATION_RECOVERY", "通信恢复接口", ["AIS_SRS_INTERNAL_MODULE_DATA_FLOW", "AIS_SRS_COMMUNICATION_RECOVERY", "AIS_SRS_COMMUNICATION_INPUT_FILTER"], "软件接口、状态约束接口", "既有以太网、串口转接板和 TTL 通信链路", "通信数据接入与分发模块及相应业务处理模块", "通信异常期间的数据接入和恢复后的数据传递；未规定的恢复时序、重试次数和错误码为未规定。", "通信异常时不将不完整或未通过有效性检查的数据送入相应业务接口；通信恢复后沿既有链路继续进行数据接入、分发和结果传递。", "无效或不完整数据不进入相应业务接口，通信恢复后数据传递继续进行。"),
    ("射频处理边界接口", "AIS_RF_RECEIVE_PROCESSING_INTERFACE", "AIS_IRS_RF_RECEIVE_PROCESSING", "AIS 接收处理边界接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_AIS_SIGNAL_INPUT", "AIS_SRS_AIS_MESSAGE_PARSE"], "软件接口、软硬件处理边界接口", "AIS 核心板射频接收部分", "AIS 接收处理模块", "AIS 核心板射频接收部分取得的 AIS 信息；物理射频信号不属于软件接口数据。", "AIS 接收处理模块接收 AIS 信息，参与解析和接收处理，并将解析结果交给通信数据接入与分发模块。", "AIS 信息进入接收处理链路，物理射频信号的实际接收由射频硬件完成。"),
    ("射频处理边界接口", "AIS_AIVDM_FORMAT_OUTPUT_INTERFACE", "AIS_IRS_RF_AIVDM_FORMAT_OUTPUT", "AIVDM 结果形成接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_AIVDM_RESULT_FORM", "AIS_SRS_RESULT_FORMAT_CONSTRAINT"], "软件接口、数据接口", "AIS 接收处理模块", "通信数据接入与分发模块", "通过检查的 AIS 解析结果形成的标准 AIVDM 数据。", "AIS 接收处理模块将通过检查的 AIS 解析结果组织为标准 AIVDM 数据并输出，未通过检查的解析结果不得作为有效 AIVDM 数据输出。", "有效 AIVDM 数据交给通信数据接入与分发模块，进入上行链路。"),
    ("射频处理边界接口", "AIS_RECEIVE_TRANSMIT_CONTROL_INDEPENDENCE_INTERFACE", "AIS_IRS_RF_RECEIVE_TRANSMIT_INDEPENDENCE", "收发处理独立性接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_RECEIVE_CONTINUITY", "AIS_SRS_TRANSMIT_CONTROL_RECEIVE_INDEPENDENCE"], "软件接口、处理约束接口", "发射控制处理模块", "AIS 接收处理模块", "发射通道启停控制结果与 AIS 接收、解析及接收数据上报处理之间的职责关系。", "发射控制处理模块形成的发射通道开启或关闭控制结果仅影响 AIS 信号发射处理，不停止 AIS 接收处理模块的接收、解析和接收数据上报处理。", "发射控制变化不影响 AIS 接收处理和接收数据上报。"),
    ("射频处理边界接口", "AIS_NAVIGATION_PROCESSING_INTERFACE", "AIS_IRS_RF_NAVIGATION_PROCESSING", "导航数据发射处理接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_NAVIGATION_DATA_RECEIVE", "AIS_SRS_NAVIGATION_DATA_VALIDATION", "AIS_SRS_TRANSMIT_RESULT_FORM"], "软件接口、数据接口", "通信数据接入与分发模块", "导航数据与 AIS 发射处理模块", "位置、航向等外部导航数据及其有效性检查结果。", "导航数据与 AIS 发射处理模块接收并检查外部导航数据，将通过检查的导航数据用于 AIS 发射处理。", "有效导航数据进入 AIS 发射处理，未通过检查的数据不形成有效发射处理输入。"),
    ("射频处理边界接口", "AIS_NAVIGATION_SOURCE_INTERFACE", "AIS_IRS_RF_NAVIGATION_SOURCE", "导航数据来源边界接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_NAVIGATION_SOURCE_BOUNDARY"], "软件接口、边界约束接口", "上位机侧配套软件", "导航数据与 AIS 发射处理模块", "位置、航向等外部导航数据经既有以太网、串口转接板和 TTL 链路进入板载软件；系统不设置外接 GNSS 定位天线接口，软件不接收、不依赖 PPS 秒脉冲同步信号。", "导航数据与 AIS 发射处理模块使用经既有通信链路进入的软件导航数据，不建立未规定的外接 GNSS 或 PPS 接口。", "导航数据来源边界保持为上位机通信链路。"),
    ("射频处理边界接口", "AIS_TRANSMIT_RESULT_INTERFACE", "AIS_IRS_RF_TRANSMIT_RESULT", "AIS 发射处理结果接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_TRANSMIT_RESULT_FORM", "AIS_SRS_AIS_SIGNAL_TRANSMIT"], "软件接口、数据接口", "导航数据与 AIS 发射处理模块", "AIS 核心板射频发射部分", "基于有效外部导航数据、本机船舶基础信息和发射通道控制结果形成的 AIS 发射处理结果。", "导航数据与 AIS 发射处理模块形成有效 AIS 发射处理结果并交给 AIS 核心板射频发射部分。", "有效 AIS 发射处理结果到达射频发射部分并作为实际发射的处理输入。"),
    ("射频处理边界接口", "AIS_RF_TRANSMIT_BOUNDARY_INTERFACE", "AIS_IRS_RF_TRANSMIT_BOUNDARY", "射频发射软硬件边界接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_AIS_SIGNAL_TRANSMIT", "AIS_SRS_HARDWARE_RESPONSIBILITY_BOUNDARY"], "软件接口、软硬件处理边界接口", "导航数据与 AIS 发射处理模块、发射控制处理模块", "AIS 核心板射频发射部分", "AIS 发射处理结果和发射通道控制结果；物理射频信号不属于软件接口数据。", "软件输出 AIS 发射处理结果和相关控制结果，AIS 核心板射频发射部分依据这些结果完成物理射频发射。", "软件结果到达射频发射部分，软件不将物理射频信号实际输出描述为软件接口数据。"),
    ("射频处理边界接口", "AIS_TRANSMIT_COMMAND_PROCESSING_INTERFACE", "AIS_IRS_RF_TRANSMIT_COMMAND_PROCESSING", "发射控制指令处理接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_TRANSMIT_CONTROL_COMMAND_RECEIVE", "AIS_SRS_TRANSMIT_CONTROL_VALIDATION"], "软件接口、控制接口", "通信数据接入与分发模块", "发射控制处理模块", "发射开启或关闭指令及其有效性检查结果。", "发射控制处理模块接收并检查发射控制指令，形成发射通道启停控制结果。", "有效指令形成可供 AIS 核心板使用的发射通道控制结果。"),
    ("射频处理边界接口", "AIS_TRANSMIT_ENABLE_RESULT_INTERFACE", "AIS_IRS_RF_TRANSMIT_ENABLE_RESULT", "发射通道开启结果接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_TRANSMIT_CHANNEL_ENABLE"], "软件接口、控制接口", "发射控制处理模块", "AIS 核心板射频发射部分", "发射通道开启控制结果。", "有效发射开启指令形成发射通道开启控制结果并提供给 AIS 核心板，使有效 AIS 发射处理结果进入射频发射链路。", "AIS 核心板获得发射通道开启控制结果，发射处理结果可以进入发射链路。"),
    ("射频处理边界接口", "AIS_TRANSMIT_DISABLE_RESULT_INTERFACE", "AIS_IRS_RF_TRANSMIT_DISABLE_RESULT", "发射通道关闭结果接口", ["AIS_SRS_INTERNAL_RF_BOUNDARY", "AIS_SRS_TRANSMIT_CHANNEL_DISABLE", "AIS_SRS_RECEIVE_CONTINUITY"], "软件接口、控制接口", "发射控制处理模块", "AIS 核心板射频发射部分", "发射通道关闭控制结果。", "有效发射关闭指令形成发射通道关闭控制结果并提供给 AIS 核心板；该结果不得停止 AIS 接收处理模块的接收、解析和接收数据上报处理。", "AIS 核心板停止 AIS 信号发射，AIS 接收处理和接收数据上报继续进行。"),
]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_registry() -> tuple[dict, list[dict]]:
    objects = {}
    relations = []
    for line in REGISTRY.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record["record_type"] == "object":
            objects[record["id"]] = record
        else:
            relations.append(record)
    return objects, relations


def parse_task() -> dict[str, str]:
    text = TASK.read_text(encoding="utf-8")
    matches = list(re.finditer(r"需求标识符：([^\n]+)\n\n(.*?)(?=\n\n需求标识符：|\Z)", text, re.S))
    return {m.group(1).strip(): re.sub(r"\s+", " ", m.group(2).strip()) for m in matches}


def registry_source(objects: dict, name: str) -> tuple[str, dict]:
    obj = next(value for value in objects.values() if value.get("name") == name)
    return obj["id"], obj["source"]


def upstream_sources(objects: dict, names: list[str]) -> list[dict]:
    result = []
    for name in names:
        obj = next(value for value in objects.values() if value.get("name") == name)
        result.append(obj)
    return result


def child_table(child: dict) -> str:
    rows = [
        ("接口名称", child["display"]),
        ("唯一标识符", child["formal"]),
        ("接口描述", child["description"]),
        ("优先级", "未规定"),
        ("主要交互方（来源）", child["source_actor"]),
        ("主要交互方（接受者）", child["receiver"]),
        ("接口类型", child["type"]),
        ("接口数据描述（含数据类型、大小、格式、发送速率、计量单位……举例）", child["data"]),
        ("处理逻辑与系统用途", child["logic"]),
        ("系统响应/结果", child["result"]),
    ]
    lines = ["[[表: 接口信息表]]", "", "| 条目 | 内容 |", "|---|---|"]
    lines.extend(f"| {key} | {value} |" for key, value in rows)
    return "\n".join(lines)


def parent_table(parent: dict) -> str:
    rows = [
        ("接口名称", parent["name_cn"]),
        ("唯一标识符", parent["formal"]),
        ("接口描述", parent["description"]),
        ("优先级", "未规定"),
        ("主要交互方（来源）", parent["source"]),
        ("主要交互方（接受者）", parent["receiver"]),
        ("接口类型", parent["type"]),
        ("接口数据描述（含数据类型、大小、格式、发送速率、计量单位……举例）", parent["data"]),
        ("处理逻辑与系统用途", parent["logic"]),
        ("系统响应/结果", parent["result"]),
    ]
    lines = ["[[表: 接口信息表]]", "", "| 条目 | 内容 |", "|---|---|"]
    lines.extend(f"| {key} | {value} |" for key, value in rows)
    return "\n".join(lines)


def build() -> tuple[list[dict], list[dict], str]:
    objects, relations = load_registry()
    task = parse_task()
    for _, task_name, *_ in CHILDREN:
        if task_name not in task:
            raise RuntimeError(f"software_interface_task.md 缺少来源：{task_name}")

    component_by_task = {}
    for _, task_name, *_ in CHILDREN:
        task_id, task_source = registry_source(objects, task_name)
        component_by_task[task_name] = (task_id, task_source)
    realized = {}
    for rel in relations:
        if rel["relation_type"] == "realized_by" and rel["from_id"] in {v[0] for v in component_by_task.values()}:
            realized[rel["from_id"]] = rel["to_id"]

    source_blocks = []
    objects_delta = []
    relations_delta = []
    children_for_md = []
    for index, (parent_cn, task_name, formal, display, srs_names, intf_type, source_actor, receiver, data, logic, result) in enumerate(CHILDREN, 1):
        description = task[task_name]
        source_text = f"{formal}\n\n{description}"
        source_locator = f"{parent_cn}/{display}/{formal}"
        source_blocks.append(f"### {source_locator}\n\n{source_text}\n")
        temp_id = f"@irs_atomic_{index:02d}"
        objects_delta.append({
            "temp_id": temp_id,
            "object_type": "REQ",
            "category": "IF",
            "name": formal,
            "description": description,
            "source": {
                "document_code": "RSC2.AIS.IRS",
                "path": "process/IRS_requirements_atomic_rebuild/intermediate/irs_atomic_source.md",
                "locator": source_locator,
                "text": source_text,
                "sha256": sha(source_text),
            },
        })
        for srs_obj in upstream_sources(objects, srs_names):
            relations_delta.append({
                "relation_type": "derived_from",
                "from_id": temp_id,
                "to_id": srs_obj["id"],
                "source": srs_obj["source"],
            })
        task_id, task_source = component_by_task[task_name]
        if task_id in realized:
            relations_delta.append({
                "relation_type": "realized_by",
                "from_id": temp_id,
                "to_id": realized[task_id],
                "source": task_source,
            })
        children_for_md.append({
            "parent": parent_cn,
            "display": display,
            "formal": formal,
            "description": description,
            "srs": srs_names,
            "type": intf_type,
            "source_actor": source_actor,
            "receiver": receiver,
            "data": data,
            "logic": logic,
            "result": result,
        })

    source_text = "# IRS 原子接口细化来源\n\n" + "\n".join(source_blocks)
    source_path = INTERMEDIATE / "irs_atomic_source.md"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text(source_text, encoding="utf-8")
    delta = {
        "target_kind": "non_word",
        "validation": {"content_validated": True},
        "objects": objects_delta,
        "relations": relations_delta,
    }
    delta_path = INTERMEDIATE / "trace_delta.json"
    delta_path.write_text(json.dumps(delta, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        "## 接口标识和接口图",
        "",
        "本章节将 CSCI 外部接口需求和 CSCI 内部接口需求中的 7 项直接 SRS 接口需求细化为 4 个真实接口边界和 31 个可独立理解、实现和验证的 IRS 原子接口需求。4 个父接口边界分别为上位机以太网通信接口、内部 TTL 通信接口、软件模块间数据接口和射频处理边界接口；每个父接口下的原子接口需求保持同一真实边界，不把数据类别虚构为新的物理接口。",
        "",
        "本次覆盖的直接 SRS 接口需求为 AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION、AIS_SRS_EXTERNAL_INTERFACE_DATA、AIS_SRS_EXTERNAL_INTERFACE_PROTOCOL、AIS_SRS_EXTERNAL_INTERFACE_BOUNDARY、AIS_SRS_INTERNAL_TTL_INTERFACE、AIS_SRS_INTERNAL_MODULE_DATA_FLOW 和 AIS_SRS_INTERNAL_RF_BOUNDARY。原子接口需求同时引用相关功能 SRS 和既有软件接口细化资料，用于明确输入、输出、数据方向、处理职责和软硬件边界。",
        "",
        "![IRS 接口细化关系图](../process/IRS_requirements_atomic_rebuild/diagrams/irs_interface_refinement_relationship.png)",
        "",
        "((IRS 接口细化关系图))",
        "",
    ]
    for parent_cn, parent in PARENTS.items():
        parent_id = next(value["id"] for value in objects.values() if value.get("name") == parent["name"])
        md_parent = dict(parent)
        md_parent.update({"name_cn": parent_cn, "formal": parent["name"]})
        md_lines.extend([f"## {parent_cn}/{parent['name']}", "", parent["description"], "", parent_table(md_parent), ""])
        for child in children_for_md:
            if child["parent"] != parent_cn:
                continue
            md_lines.extend([f"### {child['display']}/{child['formal']}", "", child["description"], "", child_table(child), ""])
    return objects_delta, relations_delta, "\n".join(md_lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    _, _, markdown = build()
    if args.final:
        OUTPUT.write_text(markdown, encoding="utf-8")
        print(f"wrote {OUTPUT}")
    else:
        draft = INTERMEDIATE / "IRS_requirements_atomic_draft.md"
        draft.write_text(markdown, encoding="utf-8")
        print(f"wrote {draft}")


if __name__ == "__main__":
    main()
