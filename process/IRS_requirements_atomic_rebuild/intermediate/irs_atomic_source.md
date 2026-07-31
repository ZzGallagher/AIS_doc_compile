# IRS 原子接口细化来源

### 外部以太网通信接口/上位机以太网通信协议接口/AIS_IRS_EXTERNAL_ETHERNET_PROTOCOL

AIS_IRS_EXTERNAL_ETHERNET_PROTOCOL

软件与上位机之间应通过系统规定的 1 个 10/100 Mbps 自适应以太网通信接口进行双向数据交互，设备与上位机之间的数据内容和交互规则应以双方确认的软件接口协议为准。

### 外部以太网通信接口/外部导航数据输入接口/AIS_IRS_EXTERNAL_NAVIGATION_INPUT

AIS_IRS_EXTERNAL_NAVIGATION_INPUT

上位机应通过既有以太网通信链路向系统下发兼容 NMEA-0183 通信协议的位置、航向等外部导航数据，软件应接收该数据并将其作为外部导航信息处理和 AIS 发射处理的输入。

### 外部以太网通信接口/发射控制指令输入接口/AIS_IRS_EXTERNAL_TRANSMIT_CONTROL_INPUT

AIS_IRS_EXTERNAL_TRANSMIT_CONTROL_INPUT

软件应接收上位机经既有以太网通信链路下发的外部导航数据、发射开启或关闭指令以及设备配置数据，并将这些数据沿串口转接板和内部 TTL 通信链路送入板载软件的相应处理边界。

### 外部以太网通信接口/设备配置数据输入接口/AIS_IRS_EXTERNAL_CONFIGURATION_INPUT

AIS_IRS_EXTERNAL_CONFIGURATION_INPUT

软件应接收上位机经既有以太网通信链路下发的外部导航数据、发射开启或关闭指令以及设备配置数据，并将这些数据沿串口转接板和内部 TTL 通信链路送入板载软件的相应处理边界。

### 外部以太网通信接口/AIS 接收结果输出接口/AIS_IRS_EXTERNAL_AIS_RESULT_OUTPUT

AIS_IRS_EXTERNAL_AIS_RESULT_OUTPUT

软件应将 AIS 接收处理模块形成的标准 AIVDM 数据以及启动与自检处理模块形成的、需要通知上位机的自检结果或异常状态信息，沿内部 TTL 通信链路、串口转接板和既有以太网通信链路传递至上位机。

### 外部以太网通信接口/外部输入有效性检查接口/AIS_IRS_EXTERNAL_INPUT_VALIDATION

AIS_IRS_EXTERNAL_INPUT_VALIDATION

软件接收外部导航数据、发射控制指令和设备配置数据后，应在进入相应业务处理前进行有效性检查；未通过检查的数据或指令不得用于形成相应业务结果或直接改变当前设备状态。 ### 内部 TTL 通信接口

### 外部以太网通信接口/设备配置数据生成接口/AIS_IRS_EXTERNAL_CONFIGURATION_GENERATION

AIS_IRS_EXTERNAL_CONFIGURATION_GENERATION

上位机侧配套配置软件应形成 IP 地址、名称等设备配置数据，并按照双方确认的软件接口协议通过既有以太网通信链路下发至系统。

### 外部以太网通信接口/设备配置处理接口/AIS_IRS_EXTERNAL_CONFIGURATION_PROCESSING

AIS_IRS_EXTERNAL_CONFIGURATION_PROCESSING

设备配置处理模块应接收配置数据经以太网通信链路、串口转接板和 TTL 通信链路传递的输入，对 IP 地址、名称等配置数据进行有效性检查，并对通过检查的配置数据形成相应的设备配置结果。

### 外部以太网通信接口/无效配置数据隔离接口/AIS_IRS_EXTERNAL_CONFIGURATION_INVALID_DATA

AIS_IRS_EXTERNAL_CONFIGURATION_INVALID_DATA

设备配置处理模块对未通过有效性检查的配置数据不得形成用于改变当前设备状态的有效配置结果，异常配置数据的处理应保持既有设备状态不被其直接改变。

### 外部以太网通信接口/配置接口复用边界/AIS_IRS_EXTERNAL_CONFIGURATION_REUSE

AIS_IRS_EXTERNAL_CONFIGURATION_REUSE

设备配置处理应复用既有上位机通信链路，不得增加独立的外部配置接口，不得绕过串口转接板直接与 AIS 核心板建立外部连接。 ### 启动与自检处理模块接口

### 内部 TTL 通信接口/TTL 上行数据接口/AIS_IRS_INTERNAL_TTL_UPLINK_DATA

AIS_IRS_INTERNAL_TTL_UPLINK_DATA

板载软件应通过 AIS 核心板与串口转接板之间的 TTL 链路接收串口转接板传递的上位机外部导航数据、发射控制指令和设备配置数据，数据方向为串口转接板至 AIS 核心板侧板载软件。

### 内部 TTL 通信接口/TTL 下行数据接口/AIS_IRS_INTERNAL_TTL_DOWNLINK_DATA

AIS_IRS_INTERNAL_TTL_DOWNLINK_DATA

板载软件应通过 AIS 核心板与串口转接板之间的 TTL 链路向串口转接板输出 AIS 接收处理模块形成的标准 AIVDM 数据以及启动与自检处理模块形成的状态信息，数据方向为 AIS 核心板侧板载软件至串口转接板。

### 内部 TTL 通信接口/串口转接板链路边界/AIS_IRS_INTERNAL_TTL_SERIAL_ADAPTER_BOUNDARY

AIS_IRS_INTERNAL_TTL_SERIAL_ADAPTER_BOUNDARY

软件与上位机之间的数据交互应经过串口转接板完成以太网与 TTL 之间的接口转换和链路衔接，板载软件不得绕过串口转接板直接操作外部以太网接口或与上位机建立未规定的直接连接。 ### 通信数据接入与分发模块接口

### 软件模块间数据接口/导航数据模块路由接口/AIS_IRS_MODULE_NAVIGATION_ROUTING

AIS_IRS_MODULE_NAVIGATION_ROUTING

通信数据接入与分发模块应将通过内部 TTL 通信链路接收的外部导航数据传递给导航数据与 AIS 发射处理模块，传递方向为通信数据接入与分发模块至导航数据与 AIS 发射处理模块，数据对象为位置、航向等外部导航数据。

### 软件模块间数据接口/发射控制指令路由接口/AIS_IRS_MODULE_TRANSMIT_CONTROL_ROUTING

AIS_IRS_MODULE_TRANSMIT_CONTROL_ROUTING

通信数据接入与分发模块应将通过内部 TTL 通信链路接收的发射开启或关闭指令传递给发射控制处理模块，传递方向为通信数据接入与分发模块至发射控制处理模块。

### 软件模块间数据接口/配置数据模块路由接口/AIS_IRS_MODULE_CONFIGURATION_ROUTING

AIS_IRS_MODULE_CONFIGURATION_ROUTING

通信数据接入与分发模块应将通过内部 TTL 通信链路接收的设备配置数据传递给设备配置处理模块，配置数据包括 IP 地址、名称等现有资料明确的配置内容。

### 软件模块间数据接口/AIVDM 数据上行分发接口/AIS_IRS_MODULE_AIVDM_DISTRIBUTION

AIS_IRS_MODULE_AIVDM_DISTRIBUTION

通信数据接入与分发模块应接收 AIS 接收处理模块输出的标准 AIVDM 数据，并将其汇聚至上行通信链路，经内部 TTL 通信、串口转接板和以太网通信接口传递给上位机。

### 软件模块间数据接口/自检状态上行分发接口/AIS_IRS_MODULE_SELF_CHECK_STATUS_DISTRIBUTION

AIS_IRS_MODULE_SELF_CHECK_STATUS_DISTRIBUTION

通信数据接入与分发模块应接收启动与自检处理模块输出的自检结果或异常状态信息，并将其中需要通知上位机的状态沿内部 TTL 通信、串口转接板和以太网通信链路传递给上位机。 ### AIS 接收处理模块接口

### 软件模块间数据接口/启动与自检处理接口/AIS_IRS_MODULE_STARTUP_SELF_CHECK

AIS_IRS_MODULE_STARTUP_SELF_CHECK

设备获得工作电源后，板载设备软件应从固化于板上 Flash 的软件内容自动加载并启动，启动与自检处理模块应根据设备上电触发、可检测的板卡和接口状态以及通信状态组织启动与自检处理，并形成自检结果或异常状态信息。

### 软件模块间数据接口/自检状态报告接口/AIS_IRS_MODULE_SELF_CHECK_STATUS_REPORT

AIS_IRS_MODULE_SELF_CHECK_STATUS_REPORT

启动与自检处理模块形成的、需要通知上位机的自检结果或异常状态信息应输出至通信数据接入与分发模块，并沿内部 TTL 通信、串口转接板和以太网通信链路传递至上位机。

### 软件模块间数据接口/通信恢复接口/AIS_IRS_MODULE_COMMUNICATION_RECOVERY

AIS_IRS_MODULE_COMMUNICATION_RECOVERY

通信出现异常时，软件不得将不完整或未通过有效性检查的数据送入相应业务接口；通信恢复后，软件应沿既有以太网、串口转接板和 TTL 通信链路继续进行数据接入、分发和结果传递。

### 射频处理边界接口/AIS 接收处理边界接口/AIS_IRS_RF_RECEIVE_PROCESSING

AIS_IRS_RF_RECEIVE_PROCESSING

AIS 接收处理模块应接收 AIS 核心板射频接收部分取得的 AIS 信息，对接收信息进行解析和解析结果检查，并将通过检查的结果交给通信数据接入与分发模块；AIS 天线、天线馈线、射频接口和射频接收部分取得物理射频信号的过程不属于软件接口处理。

### 射频处理边界接口/AIVDM 结果形成接口/AIS_IRS_RF_AIVDM_FORMAT_OUTPUT

AIS_IRS_RF_AIVDM_FORMAT_OUTPUT

AIS 接收处理模块应将通过检查的 AIS 解析结果组织为标准 AIVDM 数据并输出至通信数据接入与分发模块，未通过检查的解析结果不得作为有效 AIVDM 数据输出。

### 射频处理边界接口/收发处理独立性接口/AIS_IRS_RF_RECEIVE_TRANSMIT_INDEPENDENCE

AIS_IRS_RF_RECEIVE_TRANSMIT_INDEPENDENCE

发射控制处理模块形成的发射通道开启或关闭控制结果不得停止 AIS 接收处理模块的接收、解析和接收数据上报处理，AIS 接收接口与发射通道启停控制之间应保持既有职责边界。 ### 导航数据与 AIS 发射处理模块接口

### 射频处理边界接口/导航数据发射处理接口/AIS_IRS_RF_NAVIGATION_PROCESSING

AIS_IRS_RF_NAVIGATION_PROCESSING

导航数据与 AIS 发射处理模块应接收通信数据接入与分发模块传递的位置、航向等外部导航数据，对输入进行有效性检查，并将通过检查的导航数据用于 AIS 发射处理。

### 射频处理边界接口/导航数据来源边界接口/AIS_IRS_RF_NAVIGATION_SOURCE

AIS_IRS_RF_NAVIGATION_SOURCE

导航数据与 AIS 发射处理模块使用的导航数据应来自上位机，并经既有以太网通信、串口转接板和 TTL 通信链路进入板载软件；系统不设置外接 GNSS 定位天线接口，软件不接收、不依赖 PPS 秒脉冲同步信号。

### 射频处理边界接口/AIS 发射处理结果接口/AIS_IRS_RF_TRANSMIT_RESULT

AIS_IRS_RF_TRANSMIT_RESULT

导航数据与 AIS 发射处理模块应根据通过检查的外部导航数据、本机船舶基础信息和发射通道控制结果形成 AIS 发射处理结果，并将有效结果交给 AIS 核心板射频发射部分。

### 射频处理边界接口/射频发射软硬件边界接口/AIS_IRS_RF_TRANSMIT_BOUNDARY

AIS_IRS_RF_TRANSMIT_BOUNDARY

软件输出的应为 AIS 发射处理结果和相关控制结果；AIS 核心板射频发射部分依据这些结果，经射频接口、天线馈线和 AIS 天线完成 AIS 信号的实际发射，软件不得将射频信号实际输出描述为软件接口数据。 ### 发射控制处理模块接口

### 射频处理边界接口/发射控制指令处理接口/AIS_IRS_RF_TRANSMIT_COMMAND_PROCESSING

AIS_IRS_RF_TRANSMIT_COMMAND_PROCESSING

发射控制处理模块应接收通信数据接入与分发模块传递的发射开启或关闭指令，对指令进行有效性检查，并形成发射通道启停控制结果。

### 射频处理边界接口/发射通道开启结果接口/AIS_IRS_RF_TRANSMIT_ENABLE_RESULT

AIS_IRS_RF_TRANSMIT_ENABLE_RESULT

当有效发射开启指令形成发射通道开启控制结果时，软件应将该控制结果提供给 AIS 核心板，使导航数据与 AIS 发射处理模块形成的有效 AIS 发射处理结果进入射频发射链路。

### 射频处理边界接口/发射通道关闭结果接口/AIS_IRS_RF_TRANSMIT_DISABLE_RESULT

AIS_IRS_RF_TRANSMIT_DISABLE_RESULT

当有效发射关闭指令形成发射通道关闭控制结果时，软件应将该控制结果提供给 AIS 核心板，使 AIS 核心板停止 AIS 信号发射；该控制结果不得停止 AIS 接收处理模块的接收、解析和接收数据上报处理。 ### 设备配置处理模块接口
