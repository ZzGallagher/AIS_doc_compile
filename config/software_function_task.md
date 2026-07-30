
### 启动与自检处理功能

需求标识符：AIS_SOFTWARE_AUTO_START

设备获得工作电源后，板载设备软件应从固化于板上 Flash 的软件内容自动加载并启动，进入启动与自检处理。

需求标识符：AIS_STARTUP_SELF_CHECK

软件启动后，应根据设备上电触发、可检测的板卡和接口状态以及通信状态组织启动和自检处理，形成自检结果或异常状态信息。

需求标识符：AIS_EXTERNAL_INPUT_VALIDATION

软件接收到外部输入数据和控制指令时，应先进行有效性检查；未通过检查的数据和指令不得直接进入相应业务处理。

需求标识符：AIS_SELF_CHECK_STATUS_REPORT

启动与自检处理形成的、需要通知上位机的自检结果或异常状态信息，应交给通信数据接入与分发模块，并经 AIS 核心板与串口转接板之间的 TTL 链路、串口转接板和以太网链路发送至上位机。

需求标识符：AIS_POWER_FUNCTION_BOUNDARY

软件应参与工作电源获得后的自动加载、启动和自检处理，但不得承担电源板的供电转换，也不得将硬件接口防护动作描述为软件执行功能。

### 通信数据接入与分发功能

需求标识符：AIS_UPLINK_DATA_RECEIVE

软件应接收串口转接板经 TTL 链路送达的上位机数据，接收对象至少包括外部导航数据、发射控制指令和设备配置数据。

需求标识符：AIS_DATA_PURPOSE_IDENTIFICATION

软件应根据接入数据的用途识别结果，将外部导航数据、发射控制指令和设备配置数据分别交给导航数据与 AIS 发射处理模块、发射控制处理模块或设备配置处理模块。

需求标识符：AIS_DOWNLINK_RESULT_TRANSFER

软件应接收 AIS 接收处理模块形成的 AIVDM 数据以及启动与自检处理模块形成的状态信息，并通过 TTL 链路交给串口转接板，由串口转接板转换为以太网数据后发送至上位机。

需求标识符：AIS_COMMUNICATION_INPUT_FILTER

通信数据接入与分发模块接收到异常或未通过有效性检查的数据时，不得将其分发给相应业务处理模块；通信恢复后，软件应沿既有链路继续传递通过检查的数据。

需求标识符：AIS_ETHERNET_INTERFACE_BOUNDARY

软件应通过串口转接板与外部上位机进行以太网数据交互，不得跨越串口转接板的硬件边界直接操作外部以太网接口。

### AIS 接收处理功能

需求标识符：AIS_AIS_SIGNAL_INPUT

软件应接收 AIS 核心板射频接收部分从 AIS 天线、天线馈线和射频接口接收链路取得的 AIS 信息，并在 AIS 核心板内参与 AIS 信息接收处理。

需求标识符：AIS_AIS_MESSAGE_PARSE

软件应对取得的 AIS 信息进行解析，并对解析结果进行检查，以区分通过检查的有效结果和未通过检查的结果。

需求标识符：AIS_AIVDM_RESULT_FORM

软件应将通过检查的 AIS 解析结果组织为标准 AIVDM 数据。

需求标识符：AIS_AIVDM_UPLINK_REPORT

软件应将形成的 AIVDM 数据交给通信数据接入与分发模块，使其沿 TTL 通信、串口转接板和以太网链路传递至上位机；上位机侧传输使用系统既有的 10/100 Mbps 自适应以太网通信接口。

需求标识符：AIS_RECEIVE_CONTINUITY

软件接收到发射通道开启或关闭控制结果时，应仅改变发射通道的启停关系，不得停止 AIS 接收处理模块的接收、解析和上报处理。

### 导航数据与 AIS 发射处理功能

需求标识符：AIS_NAVIGATION_DATA_RECEIVE

软件应接收通信数据接入与分发模块传递的位置、航向等外部导航数据，并将其作为导航数据与 AIS 发射处理模块的输入。

需求标识符：AIS_NAVIGATION_PROTOCOL_COMPATIBILITY

软件应兼容 NMEA-0183 通信协议，并按照双方确认的软件接口协议接收上位机下发的导航数据；未由现有资料规定的接口字段和交互细节不在本章节另行限定。

需求标识符：AIS_NAVIGATION_DATA_VALIDATION

软件应对接收的外部导航数据进行有效性检查；未通过检查的导航数据不得进入相应的 AIS 发射处理。

需求标识符：AIS_NAVIGATION_SOURCE_BOUNDARY

软件应使用来自上位机的外部导航数据参与 AIS 发射处理，不得设置或依赖外接 GNSS 定位天线，不得接收或依赖 PPS 秒脉冲同步信号。

需求标识符：AIS_TRANSMIT_RESULT_FORM

软件应根据通过检查的外部导航数据、本机船舶基础信息和发射通道控制结果形成 AIS 发射处理结果。

需求标识符：AIS_AIS_SIGNAL_TRANSMIT

在发射通道处于开启状态时，软件应将有效 AIS 发射处理结果交给 AIS 核心板射频发射部分，由 AIS 核心板射频发射部分、射频接口、天线馈线和 AIS 天线完成 AIS 信号对外发射；软件不得将射频信号实际发射描述为软件执行动作。

### 发射控制处理功能

需求标识符：AIS_TRANSMIT_CONTROL_COMMAND_RECEIVE

软件应接收通信数据接入与分发模块传递的发射开启或关闭指令。

需求标识符：AIS_TRANSMIT_CONTROL_VALIDATION

软件应对发射开启或关闭指令进行有效性检查，并将通过检查的指令转换为发射通道启停控制结果。

需求标识符：AIS_TRANSMIT_CHANNEL_ENABLE

当有效发射开启指令形成发射通道开启控制结果时，软件应允许导航数据与 AIS 发射处理模块形成的有效 AIS 发射结果进入射频发射链路。

需求标识符：AIS_TRANSMIT_CHANNEL_DISABLE

当有效发射关闭指令形成发射通道关闭控制结果时，软件应使 AIS 核心板停止 AIS 信号发射。

需求标识符：AIS_TRANSMIT_CONTROL_RECEIVE_INDEPENDENCE

发射通道启停控制结果不得作用于 AIS 接收处理模块；在发射通道开启或关闭期间，软件应继续执行 AIS 接收、解析和接收数据上报处理。

### 设备配置处理功能

需求标识符：AIS_CONFIGURATION_DATA_FORM

上位机侧配套配置软件应形成设备 IP 地址、名称等配置数据。

需求标识符：AIS_CONFIGURATION_DATA_DELIVERY

上位机侧配套配置软件应按照双方确认的软件接口协议，通过既有以太网通信链路下发设备配置数据；配置数据应经串口转接板完成以太网与 TTL 接口转换后进入板载软件。

需求标识符：AIS_CONFIGURATION_DATA_RECEIVE

板载软件应由通信数据接入与分发模块接收串口转接板经 TTL 链路传递的设备配置数据，并将其交给设备配置处理模块。

需求标识符：AIS_CONFIGURATION_DATA_VALIDATION

设备配置处理模块应对接收的 IP 地址、名称等配置数据进行有效性检查，并区分通过检查的有效配置数据和异常配置数据。

需求标识符：AIS_CONFIGURATION_RESULT_FORM

对于通过检查的配置数据，软件应形成相应的设备配置结果；对于异常配置数据，软件不得使用其改变当前设备状态。

需求标识符：AIS_CONFIGURATION_INTERFACE_REUSE

设备配置处理功能应复用既有上位机通信链路，不得增加独立的外部配置接口，也不得绕过串口转接板直接与 AIS 核心板建立外部连接。

### 通信处理与软硬件边界功能

需求标识符：AIS_EXTERNAL_COMMUNICATION_LINK

软件参与的外部通信应以系统唯一的 10/100 Mbps 自适应以太网通信接口为对外链路；设备与上位机之间的数据内容和交互规则应以双方确认的软件接口协议为准。

需求标识符：AIS_INTERNAL_TTL_COMMUNICATION

软件应通过 AIS 核心板与串口转接板之间的 TTL 链路双向传递上位机业务数据、发射控制指令、设备配置数据、AIS 接收结果和自检状态。

需求标识符：AIS_RESULT_FORMAT_CONSTRAINT

软件应按现有资料规定的格式组织输出结果，其中 AIS 接收结果按标准 AIVDM 数据格式传递给上位机；软件不得扩展资料未规定的报文结构、通信状态机、重传、超时、校验方式、缓存或连接管理机制。

需求标识符：AIS_COMMUNICATION_RECOVERY

通信出现异常时，软件不得使用不完整或未通过检查的数据；通信恢复后，软件应沿既有 TTL、串口转接板和以太网链路继续进行数据传递。

需求标识符：AIS_HARDWARE_RESPONSIBILITY_BOUNDARY

软件应通过数据处理结果和控制结果与 AIS 核心板协同完成 AIS 业务；AIS 信号的实际接收与发射由 AIS 核心板射频部分、射频接口、天线馈线和 AIS 天线完成，软件不得替代上述硬件职责。
