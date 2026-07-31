### 上位机以太网通信接口

AIS_IRS_EXTERNAL_ETHERNET_INTERFACE

本 IRS 接口需求由 AIS_SRS_EXTERNAL_INTERFACE_IDENTIFICATION、AIS_SRS_EXTERNAL_INTERFACE_DATA、AIS_SRS_EXTERNAL_INTERFACE_PROTOCOL 和 AIS_SRS_EXTERNAL_INTERFACE_BOUNDARY 共同细化形成。接口对端为上位机侧配套软件，接口通过既有的 1 个 10/100 Mbps 自适应以太网通信接口与上位机进行双向数据交互；上位机向 CSCI 发送外部导航数据、发射开启或关闭指令以及设备配置数据，CSCI 向上位机传递有效 AIS 接收结果、自检结果或异常状态信息。设备与上位机之间的数据内容和交互规则遵循双方确认的软件接口协议，导航数据接口兼容 NMEA-0183 通信协议；以太网与内部 TTL 之间的接口转换和链路衔接由串口转接板完成，软件不跨越串口转接板直接操作外部以太网接口。

### 内部 TTL 通信接口

AIS_IRS_INTERNAL_TTL_INTERFACE

本 IRS 接口需求由 AIS_SRS_INTERNAL_TTL_INTERFACE 细化形成。板载软件与串口转接板之间通过 AIS 核心板与串口转接板之间的双向 TTL 链路传递上位机业务数据、发射控制指令、设备配置数据、AIS 接收结果和自检状态信息；上位机输入沿串口转接板和 TTL 链路进入板载软件，板载软件形成的 AIS 接收结果和自检状态沿相反方向返回串口转接板并进入上位机通信链路。该接口只描述软件可见的数据和状态传递，不扩展未由受控资料规定的 TTL 报文字段、长度、速率或通信状态机。

### 软件模块间数据接口

AIS_IRS_INTERNAL_MODULE_DATA_FLOW

本 IRS 接口需求由 AIS_SRS_INTERNAL_MODULE_DATA_FLOW 细化形成。通信数据接入与分发模块将外部导航数据传递至导航数据与 AIS 发射处理模块，将发射开启或关闭指令传递至发射控制处理模块，将设备配置数据传递至设备配置处理模块；通信数据接入与分发模块接收 AIS 接收处理模块形成的标准 AIVDM 数据以及启动与自检处理模块形成的状态信息，并将其送入上行链路。该接口保持既有软件模块职责和数据方向，不新增未由资料规定的接口函数、数据结构、消息字段、返回值或异常码。

### 射频处理边界接口

AIS_IRS_INTERNAL_RF_BOUNDARY

本 IRS 接口需求由 AIS_SRS_INTERNAL_RF_BOUNDARY 细化形成。AIS 接收处理模块从 AIS 核心板射频接收部分取得 AIS 信息并参与接收处理；导航数据与 AIS 发射处理模块向 AIS 核心板射频发射部分提供有效 AIS 发射处理结果，发射控制处理模块向射频发射部分提供发射通道控制结果。AIS 天线、天线馈线、射频接口以及射频部分对物理射频信号的实际接收和发射不属于本软件内部接口，软件只处理经边界传递的 AIS 信息、发射处理结果和发射通道控制结果。
