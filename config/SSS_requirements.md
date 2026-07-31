## 要求的状态和方式

需求标识符：AIS_SSS_SYSTEM_PURPOSE

系统应通过甚高频（VHF）频道广播船名、呼号等信息，使附近船舶和岸台能够识别、追踪目标，并自动发送和接收船位、航速、航向等动态信息。

需求标识符：AIS_SSS_SYSTEM_COMPOSITION

系统应由 AIS 机箱、AIS 主板、AIS 天线和天线馈线组成，并形成可独立完成 AIS 信息接收、处理、发射和上位机通信的完整交付对象。

需求标识符：AIS_SSS_SYSTEM_CONFIGURATION

系统应形成样机一和样机二两种交付形态；样机一由 AIS 主板、AIS 天线和天线馈线组成，样机二由 AIS 机箱、AIS 主板、AIS 天线和天线馈线组成。

需求标识符：AIS_SSS_STARTUP_STATE

系统获得工作电源后，应自动加载板载 Flash 中固化的软件并启动，进入启动与自检状态；完成启动与自检后，应进入能够执行规定业务功能的工作状态。

需求标识符：AIS_SSS_TRANSMIT_RECEIVE_STATE

系统应支持 AIS 发射通道开启和关闭两种控制状态；发射通道启停状态变化不得影响 AIS 信息接收、解析和向上位机传递功能。

## 系统能力需求

需求标识符：AIS_SSS_AIS_SIGNAL_RECEIVE

系统应通过 AIS 天线接收其他船舶的 AIS 信号，并对接收到的 AIS 信息进行处理。

需求标识符：AIS_SSS_AIS_MESSAGE_PROCESSING

系统应对接收到的 AIS 信息进行解析，并将解析结果区分为可用于后续传递的有效结果和不应继续使用的无效结果。

需求标识符：AIS_SSS_AIVDM_RESULT_OUTPUT

系统应将有效的 AIS 解析结果按标准 AIVDM 数据格式传递给上位机。

需求标识符：AIS_SSS_REMOTE_TRANSMIT_CONTROL

系统应接收上位机通过通信接口下发的发射控制指令，并支持远程开启或关闭 AIS 信号发射通道。

需求标识符：AIS_SSS_TRANSMIT_ENABLE_BEHAVIOR

系统接收到有效的发射开启控制指令后，应允许依据有效外部导航数据形成的本机 AIS 发射信息通过 AIS 射频链路对外发射。

需求标识符：AIS_SSS_TRANSMIT_DISABLE_BEHAVIOR

系统接收到有效的发射关闭控制指令后，应停止 AIS 信号发射通道的对外发射。

需求标识符：AIS_SSS_NAVIGATION_DATA_RECEIVE

系统应接收外部上位机下发的位置、航向等导航数据，并将其作为本机船舶基础信息参与 AIS 信号发射。

需求标识符：AIS_SSS_NMEA_PROTOCOL_COMPATIBILITY

系统应兼容 NMEA-0183 通信协议，并能够按照双方确认的软件接口协议接收上位机下发的外部导航数据。

需求标识符：AIS_SSS_NAVIGATION_DATA_VALIDATION

系统使用外部导航数据参与 AIS 发射前，应对该数据进行有效性检查；未通过检查的导航数据不得用于形成 AIS 发射信息。

需求标识符：AIS_SSS_EXTERNAL_NAVIGATION_OPERATION

系统工作过程中应依托外部输入的导航数据独立运行，不得要求外接 GNSS 定位天线提供工作所需的定位数据。

需求标识符：AIS_SSS_PPS_INDEPENDENT_OPERATION

系统工作过程中不得接收或依赖 PPS 秒脉冲同步信号。

需求标识符：AIS_SSS_DEVICE_CONFIGURATION

系统应提供设备配置能力，至少支持对 IP 地址、名称等设备信息进行配置。

需求标识符：AIS_SSS_SELF_CHECK

系统应具备启动自检能力，并应形成自检结果或异常状态信息。

需求标识符：AIS_SSS_SELF_CHECK_REPORT

系统应能够将需要通知上位机的自检结果或异常状态信息传递给上位机。

需求标识符：AIS_SSS_EXTERNAL_INPUT_PROTECTION

系统接收到外部导航数据、发射控制指令或配置数据时，应进行有效性检查；未通过检查的外部输入不得直接改变系统工作状态、发射状态或设备配置。

需求标识符：AIS_SSS_COMMUNICATION_EXCEPTION_BEHAVIOR

系统发生通信异常时，不得使用不完整或未通过有效性检查的数据执行相应业务处理；通信恢复后，应继续传递通过检查的业务数据。

## 系统外部接口需求

需求标识符：AIS_SSS_SAMPLE_ONE_POWER_INTERFACE

样机一应设置电源接口，接口形式为焊盘；Vin 应连接 DC +27 V，GND 应连接 GND，接口用途为接收开关电源提供的直流工作电源。

需求标识符：AIS_SSS_SAMPLE_ONE_ETHERNET_INTERFACE

样机一应设置与上位机通信的以太网接口，接口形式为 RJ45 座，并应采用标准 T568B 定义。

需求标识符：AIS_SSS_SAMPLE_ONE_RF_INTERFACE

样机一应设置连接 AIS 天线的射频接口，接口形式为 SMA 母座，内导体为 RF_OUT，外导体为 GND，用于 AIS 信号接收和发射。

需求标识符：AIS_SSS_SAMPLE_ONE_FEEDER

样机一天线馈线应由乙方提供，长度应不大于 0.5 m。

需求标识符：AIS_SSS_SAMPLE_TWO_POWER_INTERFACE

样机二应设置电源接口，接口形式为 JY27496E11F02PN-H 插座；A 应连接 DC +27 V，B 应连接 GND，接口用途为接收开关电源提供的直流工作电源。

需求标识符：AIS_SSS_SAMPLE_TWO_ETHERNET_INTERFACE

样机二应设置与上位机通信的以太网接口，接口形式为 JY27496E11F98SN-H 插座；A、B、C、D 分别连接 TXD+、TXD-、RXD+、RXD-。

需求标识符：AIS_SSS_SAMPLE_TWO_RF_INTERFACE

样机二应设置射频接口，接口形式为 SMA 母座，内导体为 RF_OUT，外导体为 GND；该接口应连接端盖，并通过端盖连接 AIS 天线，用于 AIS 信号接收和发射。

需求标识符：AIS_SSS_SAMPLE_TWO_FEEDER

样机二天线馈线应由乙方提供，长度应不大于 0.5 m。

需求标识符：AIS_SSS_SAMPLE_TWO_CONNECTOR_SUPPLY

样机二的电源接口航空连接器插座和以太网接口航空连接器插座应由甲方提供。

需求标识符：AIS_SSS_ANTENNA_INTERFACE

所有样机应配备同型号天线；天线应采用 SMA 母座，内导体为 RF_OUT，外导体为 GND，用于 AIS 信号接收和发射。

需求标识符：AIS_SSS_UPPER_COMPUTER_INTERFACE

系统应通过以太网通信接口与上位机进行双向数据交互，至少承载 AIS 接收结果、外部导航数据、发射控制指令、设备配置数据以及自检结果或异常状态信息。

需求标识符：AIS_SSS_SOFTWARE_PROTOCOL_INTERFACE

系统与上位机的软件接口应遵循双方确认的软件接口协议；未由该协议或受控技术要求明确的字段和交互细节，不在本章节另行限定。

需求标识符：AIS_SSS_NAVIGATION_INTERFACE

系统接收外部位置、航向等导航数据的接口应支持 NMEA-0183 通信协议，并应能够将符合要求的导航数据用于本机 AIS 信号发射。

## 系统内部接口需求

需求标识符：AIS_SSS_INTERNAL_POWER_INTERFACE

系统内部电源供给部分应向 AIS 主板和串口转接部分提供 DC 12 V 工作电源，以支撑系统内部 AIS 业务处理和通信接口转换功能。

需求标识符：AIS_SSS_INTERNAL_TTL_INTERFACE

串口转接部分与 AIS 主板之间应通过双向 TTL 通信传递上位机输入数据和系统输出数据。

需求标识符：AIS_SSS_INTERNAL_RF_PROCESSING_INTERFACE

AIS 主板内承担业务处理的部分与射频收发部分之间，应能够传递 AIS 接收信息、AIS 发射处理结果以及发射通道启停控制结果。

需求标识符：AIS_SSS_INTERNAL_DATA_DIRECTION

系统内部接口应保持输入数据、输出数据和控制信息的传输方向与系统功能要求一致，使上位机输入能够到达相应业务处理，AIS 接收结果和状态信息能够传回上位机。

需求标识符：AIS_SSS_INTERNAL_INTERFACE_BOUNDARY

系统内部供电、通信、AIS 业务处理和射频处理之间的接口边界应清晰，任何内部接口异常不得使不相关的系统功能无依据地改变工作状态。

## 系统内部数据需求

需求标识符：AIS_SSS_AIS_DATA_CONTENT

系统处理的 AIS 信息应覆盖船名、呼号以及船位、航速、航向等项目技术要求规定的船舶识别和动态信息。

需求标识符：AIS_SSS_AIVDM_DATA_FORMAT

系统向上位机输出的有效 AIS 解析结果应采用标准 AIVDM 数据格式。

需求标识符：AIS_SSS_NAVIGATION_DATA_CONTENT

系统接收的外部导航数据至少应包括位置和航向等用于形成本机船舶基础信息的数据。

需求标识符：AIS_SSS_TRANSMIT_CONTROL_DATA

系统应能够识别上位机下发的 AIS 发射通道开启或关闭控制指令，并将有效指令用于改变发射通道状态。

需求标识符：AIS_SSS_CONFIGURATION_DATA

系统应能够接收和处理设备配置数据，配置内容至少包括 IP 地址、名称等项目技术要求规定的设备信息。

需求标识符：AIS_SSS_STATUS_DATA

系统应能够形成并传递自检结果或异常状态信息，使上位机能够获得系统启动与自检状态。

需求标识符：AIS_SSS_INVALID_DATA_ISOLATION

系统对外部导航数据、发射控制指令和配置数据进行有效性检查后，未通过检查的数据不得进入对应的发射处理、状态控制或配置处理。

需求标识符：AIS_SSS_DATA_PURPOSE_SEPARATION

系统应按照外部数据的用途区分导航数据、发射控制指令和配置数据，并将其用于相应的系统功能，不得将不同用途的数据混用。

## 适应性需求

需求标识符：AIS_SSS_SAMPLE_QUANTITY

系统应提供样机一和样机二各 1 套；样机一用于功能验证，样机二用于功能验证并配合甲方完成环境应力筛选试验和高低温摸底试验。

需求标识符：AIS_SSS_SAMPLE_ONE_PHYSICAL_ADAPTABILITY

样机一的外形尺寸应不大于 190 mm（长）× 100 mm（宽）× 70 mm（高），重量应不大于 3 kg；安装尺寸应为 180 mm × 90 mm，安装孔径应为 3.5 mm。

需求标识符：AIS_SSS_SAMPLE_TWO_PHYSICAL_ADAPTABILITY

样机二的外形尺寸应为 240 mm（长）× 180 mm（宽）× 70 mm（高），重量应不大于 6 kg；安装孔距应为 208 mm × 160 mm，安装孔应为 5.5 mm 通孔。

需求标识符：AIS_SSS_ANTENNA_PHYSICAL_ADAPTABILITY

AIS 天线长度应不大于 200 mm，直径应不大于 20 mm，重量应不大于 1 kg。

需求标识符：AIS_SSS_SAMPLE_ONE_INSTALLATION_ADAPTABILITY

样机一应能够依据规定的安装尺寸和 3.5 mm 孔径完成安装，并通过规定的电源、以太网和射频接口与配套设备连接。

需求标识符：AIS_SSS_SAMPLE_TWO_INSTALLATION_ADAPTABILITY

样机二应能够依据规定的安装孔距和 5.5 mm 通孔完成安装，并通过规定的电源、以太网和射频接口与配套设备连接。

需求标识符：AIS_SSS_POWER_ADAPTABILITY

系统应在额定 DC 27 V 供电条件下工作，并应适应 DC 18 V～36 V 的允许输入电压范围。

需求标识符：AIS_SSS_NETWORK_ADAPTABILITY

系统应提供 1 个 10/100 Mbps 自适应以太网通信接口，以适应与上位机之间的规定网络通信。

## 保密性需求

需求标识符：AIS_SSS_CONFIDENTIALITY_SCOPE

现有受控技术要求未规定系统保密等级、加密算法、密钥管理、访问控制或其他独立保密性指标；本章节不新增上述未受控的保密性约束。

## 安全性需求

需求标识符：AIS_SSS_ELECTRICAL_SAFETY

系统应满足项目技术要求规定的电气安全要求，避免因电源异常导致设备损坏或系统功能失效。

需求标识符：AIS_SSS_INTERFACE_SAFETY

系统应具备与规定接口形式和接线定义相适应的接口防护能力，避免因接口误接导致设备损坏或系统功能失效。

需求标识符：AIS_SSS_COMMUNICATION_SAFETY

系统发生通信异常时，应避免异常通信数据直接造成设备损坏、发射状态失控或其他无关功能失效。

需求标识符：AIS_SSS_INPUT_SAFETY_CHECK

系统应对外部导航数据和控制指令进行有效性检查，防止异常数据影响系统正常运行。

需求标识符：AIS_SSS_TRANSMIT_CONTROL_SAFETY

系统的发射通道启停控制应仅改变发射通道状态，不得因发射控制操作停止或破坏 AIS 信息接收功能。

## 系统环境适应性需求

需求标识符：AIS_SSS_OPERATING_TEMPERATURE

系统应在 -5 ℃～+50 ℃ 工作温度范围内保持规定功能正常。

需求标识符：AIS_SSS_STORAGE_TEMPERATURE

系统应在 -30 ℃～+70 ℃ 贮存温度范围内满足规定的贮存环境要求，并在贮存后能够恢复规定功能。

需求标识符：AIS_SSS_SAMPLE_TWO_ENVIRONMENT_TEST

样机二应能够通过甲方开展的环境应力筛选试验和高低温摸底试验。

需求标识符：AIS_SSS_ENVIRONMENT_FUNCTION_MAINTENANCE

样机二在环境应力筛选试验和高低温摸底试验过程中及试验后，不应出现影响正常使用的结构损伤和功能故障。

## 其他质量特性需求

需求标识符：AIS_SSS_CONTINUOUS_RELIABILITY

系统应在规定的供电、温度及通信条件下稳定运行，AIS 信号收发、以太网通信及外部导航数据接收应连续可靠。

需求标识符：AIS_SSS_COMMUNICATION_RECOVERY

系统通信接口应具备项目技术要求规定的必要数据校验、异常处理和通信恢复能力，使通信异常不会导致系统持续处于不可恢复状态。

需求标识符：AIS_SSS_POWER_CYCLE_RECOVERY

系统异常掉电或重新上电后，应能够自动完成软件加载、启动和自检，并恢复规定的系统运行功能。

需求标识符：AIS_SSS_MAINTAINABILITY

系统应便于故障检查、拆装和维修，AIS 主板、电源、通信接口和射频接口等主要功能部分的边界应清晰，接口定义应明确。

需求标识符：AIS_SSS_FAULT_LOCALIZATION

系统发生故障时，应能够结合自检信息、通信状态及必要的检测手段对故障进行定位。

需求标识符：AIS_SSS_SUPPORTABILITY_DOCUMENTS

系统应配套提供技术说明书、使用说明书和维修说明书等资料，并应保证产品、软件及相关技术文件的状态一致和可追溯。

需求标识符：AIS_SSS_SUPPORTABILITY_USE

系统应便于现场安装、配置、使用和维护，并应能够为联试、试验及后续使用提供必要的技术支持。

需求标识符：AIS_SSS_CONFIGURATION_SOFTWARE

系统应提供配置软件，以支持设备配置和系统使用保障。

需求标识符：AIS_SSS_AIS_LISTENING_RANGE

系统应能够稳定监听并捕获半径 5 km 范围内的船舶 AIS 信号。

需求标识符：AIS_SSS_RATED_POWER

系统额定功耗应不大于 50 W。

需求标识符：AIS_SSS_TESTABILITY_FUNCTION

系统应支持对 AIS 信号接收与发射、以太网通信、外部导航数据输入、远程发射控制、自检及配置功能进行独立测试。

需求标识符：AIS_SSS_TESTABILITY_PERFORMANCE

系统应支持对 AIS 信号监听范围、供电、功耗、网络接口以及其他项目技术要求规定的性能进行检查。

需求标识符：AIS_SSS_TESTABILITY_ENVIRONMENT

系统应支持在样机二环境试验前后开展功能和性能检查，以确认环境试验对系统结构和规定功能的影响。
