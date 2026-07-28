## 系统功能设计

### 电源供给与上电启动功能

系统电源供给与上电启动功能用于将外部直流电源转换为各功能板卡所需的工作电源，并在供电条件满足要求后自动完成软件加载和系统初始化。设备外部供电额定值为 DC 27 V，允许输入范围为 18 V～36 V，整机额定功耗不大于 50 W。样机一通过 AIS 主板焊盘接入电源，其中 `Vin` 接 DC +27 V、GND 接地；样机二通过 JY27496E11F02PN-H 插座接入电源，其中 A 点接 DC +27 V、B 点接地。外部电源进入系统后由电源板进行转换和调理，形成 DC 12 V 内部电源，分别供给 AIS 核心板和串口转接板，板卡之间的供电关系与系统架构保持一致。

当输入电压处于规定范围时，AIS 核心板和串口转接板获得工作电源，固化在板上 Flash 中的设备软件自动加载并启动，随后执行上电自检并进入正常工作状态。输入电压不满足规定范围时，系统不进入正常工作状态，避免在不符合供电条件的情况下执行 AIS 收发和上位机通信。设备异常掉电后不保留依赖当前供电的运行过程；重新上电且供电恢复到规定范围后，系统按相同顺序重新完成电源转换、软件加载和自检，恢复正常运行。该功能为 AIS 信号接收、发射、以太网通信和外部导航数据接收提供统一的供电与启动基础。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":42,"rankSpacing":60},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["外部输入直流电源<br/>额定27 V"]
    N02{"输入处于<br/>18 V～36 V？"}
    N03["电源板调理并转换<br/>输出DC 12 V"]
    N04["核心板与转接板<br/>获得工作电源"]
    N05["板载Flash软件<br/>自动加载启动"]
    N06["执行上电自检并<br/>进入工作状态"]
    N07["不进入正常工作状态"]
    N01 --> N02
    N02 -->|"符合"| N03
    N03 --> N04
    N04 --> N05
    N05 --> N06
    N02 -->|"不符合"| N07
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N03,N04,N05,N06,N07 process;
    class N02 decision;
```

图 电源供给与上电启动功能流程图

### 上位机通信与接口转换功能

上位机通信与接口转换功能用于在外部上位机和 AIS 核心板之间建立双向数据与控制通道。系统对外设置 1 个 10/100 Mbps 自适应以太网通信接口。样机一采用 RJ45 座并按标准 T568B 定义连接上位机；样机二采用 JY27496E11F98SN-H 插座，其中 A、B、C、D 点分别为 TXD+、TXD-、RXD+、RXD-，通过端盖和网线连接上位机。设备与上位机之间的数据内容和交互规则执行双方确认的软件接口协议，不在系统内部另行改变该协议定义。

上位机下发的外部导航数据、发射控制指令和设备配置数据首先由以太网接口进入串口转接板，串口转接板完成外部以太网通信与内部 TTL 通信之间的转换，再将数据传递至 AIS 核心板。AIS 核心板对输入数据或指令进行有效性检查和类别识别，并交由对应功能处理；AIS 接收结果、自检结果和其他需要通知上位机的信息沿相反方向经 TTL 链路返回串口转接板，再由串口转接板转换为以太网数据发送至上位机。串口转接板只承担接口转换和链路传递职责，AIS 报文解析、导航数据使用、发射控制和设备配置均由 AIS 核心板处理。通信数据异常时，系统拒绝将无效数据用于业务处理；链路中断期间不以未校验数据改变设备状态，链路恢复后重新建立正常的数据传递。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":30,"rankSpacing":36},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["上位机发送数据<br/>配置或控制指令"]
    N02["以太网接口接收<br/>10/100 Mbps数据"]
    N03["串口转接板完成<br/>以太网／TTL转换"]
    N04["AIS核心板校验并<br/>识别输入类别"]
    N05["AIS核心板执行<br/>对应业务处理"]
    N06["处理结果经TTL与<br/>以太网反向传送"]
    N07["上位机接收结果<br/>或设备状态"]
    N01 --> N02
    N02 --> N03
    N03 --> N04
    N04 --> N05
    N05 --> N06
    N06 --> N07
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N02,N03,N04,N05,N06,N07 process;
```

图 上位机通信与接口转换功能流程图

### AIS 信息接收与上报功能

AIS 信息接收与上报功能用于持续监听周边船舶的 AIS 信号，将有效信号解析为上位机可接收的标准数据。AIS 天线通过天线馈线和 SMA 母座射频接口连接 AIS 核心板，射频接口内导体为 `RF_OUT`、外导体为 GND，承担 AIS 信号接收与发射的共用射频连接。样机一天线馈线直接连接 AIS 主板射频接口，样机二由 AIS 核心板射频接口连接端盖并由端盖连接天线；两种样机的天线馈线长度均不大于 0.5 m，且配备同型号天线。

设备工作后，AIS 天线持续接收甚高频信号并经射频链路送入 AIS 核心板。AIS 核心板完成 AIS 信号接收、信息解析和结果有效性检查，对有效解析结果形成标准 AIVDM 数据，经内部 TTL 通信链路传送至串口转接板，再通过 10/100 Mbps 自适应以太网接口发送给上位机，从而形成“AIS 天线—射频接口—AIS 核心板—TTL 通信—串口转接板—以太网—上位机”的完整接收链路。异常或无效的解析结果不作为 AIVDM 数据上报，系统继续保持监听。接收通道与发射通道的控制状态相互独立，上位机开启或关闭 AIS 发射通道均不停止 AIS 信号接收。射频链路和接收处理按照可稳定监听并捕获半径 5 km 范围内船舶 AIS 信号的性能要求工作。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":42,"rankSpacing":60},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["AIS天线捕获周边<br/>船舶VHF信号"]
    N02["射频接口与馈线<br/>传送接收信号"]
    N03["AIS核心板接收并<br/>解析AIS信息"]
    N04{"解析结果是否有效"}
    N05["生成标准AIVDM<br/>格式输出数据"]
    N06["TTL数据进入<br/>串口转接板"]
    N07["以太网发送至上位机"]
    N08["丢弃异常结果并<br/>继续监听"]
    N01 --> N02
    N02 --> N03
    N03 --> N04
    N04 -->|"有效"| N05
    N05 --> N06
    N06 --> N07
    N04 -->|"异常"| N08
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N02,N03,N05,N06,N07,N08 process;
    class N04 decision;
```

图 AIS 信息接收与上报功能流程图

### 外部导航信息接收功能

外部导航信息接收功能用于从上位机取得本船位置、航向等导航数据，并将其作为本机 AIS 信号发射的基础信息。上位机按照 NMEA-0183 通信协议和双方确认的软件接口协议组织并下发导航数据，数据经系统唯一的 10/100 Mbps 自适应以太网接口进入串口转接板，由串口转接板完成以太网与内部 TTL 通信之间的转换后传送给 AIS 核心板。该数据流与系统架构规定的“上位机—以太网—串口转接板—TTL 通信—AIS 核心板”链路一致，不绕过串口转接板直接进入 AIS 核心板。

AIS 核心板接收导航数据后进行有效性检查，仅将符合要求的位置、航向等数据更新为本船发射处理所使用的基础导航信息；异常数据不进入 AIS 信号发射处理，避免无效外部输入改变设备正常运行状态。系统不设置外接 GNSS 定位天线，不从 GNSS 获取本船导航信息，也不接收、不依赖 PPS 秒脉冲同步信号。因而，本机 AIS 发射所需的导航信息全程以外部上位机输入为依据；外部导航数据不可用或未通过有效性检查时，系统不以未确认数据完成相应发射处理。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":42,"rankSpacing":60},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["上位机下发位置<br/>航向等导航数据"]
    N02["以太网接口接收<br/>NMEA-0183数据"]
    N03["串口转接板转换为<br/>内部TTL数据"]
    N04{"AIS核心板检查<br/>输入数据有效性"}
    N05["更新本船发射所用<br/>基础导航信息"]
    N06["供AIS信号发射处理"]
    N07["拒绝异常输入数据"]
    N01 --> N02
    N02 --> N03
    N03 --> N04
    N04 -->|"有效"| N05
    N05 --> N06
    N04 -->|"异常"| N07
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N02,N03,N05,N06,N07 process;
    class N04 decision;
```

图 外部导航信息接收功能流程图

### AIS 信息发射功能

AIS 信息发射功能用于根据外部上位机提供的导航数据和本船基础信息形成 AIS 射频信号，并通过天线向附近船舶和岸台广播船名、呼号以及船位、航速、航向等信息。AIS 核心板承担本船信息处理、发射状态判断和甚高频射频输出职责。通过有效性检查的外部位置、航向等数据进入发射处理后，AIS 核心板将其作为本机船舶基础信息的一部分完成 AIS 信号处理；系统不调用外接 GNSS 定位天线或 PPS 秒脉冲作为替代输入。

AIS 核心板在发射通道处于开启状态时，将处理后的 AIS 信号由 SMA 母座射频接口输出，经不大于 0.5 m 的天线馈线送至 AIS 天线并向外发射。样机一由 AIS 主板射频接口直接连接天线馈线，样机二由机箱内射频连接引至端盖后连接天线，二者均使用内导体为 `RF_OUT`、外导体为 GND 的 SMA 母座射频接口。发射通道处于关闭状态时，AIS 核心板禁止 AIS 射频发射，不沿天线链路输出本机 AIS 信号，但 AIS 接收处理继续运行。未通过有效性检查的导航数据不用于形成发射信号，避免异常输入影响设备运行。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":42,"rankSpacing":60},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["AIS核心板取得有效<br/>外部导航数据"]
    N02["组合本船基础信息<br/>完成AIS发射处理"]
    N03{"发射通道已开启？"}
    N04["AIS核心板输出<br/>甚高频射频信号"]
    N05["馈线与AIS天线<br/>向外广播信号"]
    N06["禁止射频发射并<br/>保持接收工作"]
    N01 --> N02
    N02 --> N03
    N03 -->|"开启"| N04
    N04 --> N05
    N03 -->|"关闭"| N06
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N02,N04,N05,N06 process;
    class N03 decision;
```

图 AIS 信息发射功能流程图

### AIS 发射远程控制功能

AIS 发射远程控制功能用于允许上位机通过通信指令独立开启或关闭 AIS 信号发射通道。上位机按照双方确认的软件接口协议形成发射开启或关闭指令，指令经 10/100 Mbps 自适应以太网接口进入串口转接板，再由串口转接板转换为 TTL 数据并送至 AIS 核心板。AIS 核心板对控制指令进行有效性检查，确认指令有效后识别控制目标，并只更新发射通道的启停状态。

当控制目标为开启时，AIS 核心板允许有效的本船 AIS 信号进入射频发射链路；当控制目标为关闭时，AIS 核心板停止 AIS 信号发射。无效或不能识别的控制指令不改变当前发射状态。发射控制不作用于射频接收处理、AIS 信息解析和接收数据上报链路，因此无论发射通道处于开启还是关闭状态，AIS 天线、AIS 核心板、串口转接板和上位机构成的接收链路均持续工作，满足接收功能不受发射启停操作影响的要求。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":42,"rankSpacing":60},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["上位机下发发射<br/>开启或关闭指令"]
    N02["以太网与转接板<br/>传递控制指令"]
    N03{"AIS核心板检查<br/>控制指令有效性"}
    N04{"控制目标为开启？"}
    N05["开启AIS发射通道"]
    N06["关闭AIS发射通道"]
    N07["拒绝无效控制指令"]
    N08["AIS接收通道<br/>持续正常工作"]
    N01 --> N02
    N02 --> N03
    N03 -->|"有效"| N04
    N03 -->|"无效"| N07
    N04 -->|"开启"| N05
    N04 -->|"关闭"| N06
    N05 --> N08
    N06 --> N08
    N07 --> N08
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N02,N05,N06,N07,N08 process;
    class N03,N04 decision;
```

图 AIS 发射远程控制功能流程图

### 设备参数配置功能

设备参数配置功能用于通过配套配置软件设置设备 IP 地址、名称等参数。配置软件运行于上位机侧，配置数据按照双方确认的软件接口协议通过设备的 10/100 Mbps 自适应以太网接口下发。串口转接板接收以太网数据后完成接口转换，并通过内部 TTL 通信链路将配置数据传递给 AIS 核心板，配置过程复用既有上位机通信链路，不增加独立外部配置接口。

AIS 核心板对配置数据的内容和有效性进行检查，对有效的 IP 地址、名称等配置执行相应设置，使设备进入更新后的配置状态；对异常或不符合接口协议的配置数据予以拒绝，并保留原设备配置，不以无效输入改变当前设备状态。该功能仅采用技术要求明确的配置项目和既有通信方式，不扩展未定义的配置参数或控制接口。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":42,"rankSpacing":60},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["配置软件提交IP地址<br/>名称等参数"]
    N02["以太网接口接收<br/>配置数据"]
    N03["串口转接板转换并<br/>经TTL传输"]
    N04{"AIS核心板检查<br/>配置数据有效性"}
    N05["应用有效设备配置"]
    N06["拒绝异常数据并<br/>保留原设备配置"]
    N01 --> N02
    N02 --> N03
    N03 --> N04
    N04 -->|"有效"| N05
    N04 -->|"异常"| N06
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N02,N03,N05,N06 process;
    class N04 decision;
```

图 设备参数配置功能流程图

### 自检、状态上报与异常恢复功能

自检、状态上报与异常恢复功能用于在设备启动和运行过程中形成可供故障检查的状态信息，并在掉电或通信异常后恢复规定功能。设备上电或重新上电后，板上 Flash 中的软件自动加载，系统对可检测的板卡、接口和通信状态执行自检，形成正常自检结果或异常状态信息。自检信息由 AIS 核心板经 TTL 通信发送至串口转接板，再通过以太网接口通知上位机，使电源、AIS 核心功能、通信接口和射频接口等主要功能边界能够结合自检结果、通信状态及外部检测手段进行故障定位。

系统对外部输入数据和控制指令执行有效性检查，异常数据不进入相应业务处理，无法识别的控制指令不改变设备运行状态。以太网或内部通信出现异常时，系统不使用不完整或未通过检查的数据；通信链路恢复后，串口转接板和 AIS 核心板恢复正常数据传递。异常掉电后，设备在重新获得额定 DC 27 V、允许范围 18 V～36 V 的电源时，重新执行软件自动加载和上电自检并恢复运行。正常工作期间，AIS 信号收发、以太网通信和外部导航数据接收在规定供电、通信和 -5 ℃～+50 ℃工作温度条件下保持连续运行；样机二进行环境应力筛选和高低温摸底试验前后，可通过 AIS 接收与发射、以太网通信、外部导航输入、远程发射控制、自检和配置等既有接口分别进行功能检查，不引入架构外的测试模块。

```mermaid
%%{init: {"theme":"base","flowchart":{"curve":"linear","htmlLabels":true,"nodeSpacing":42,"rankSpacing":60},"themeVariables":{"fontFamily":"Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif","fontSize":"22px","primaryColor":"#F7F7F7","primaryBorderColor":"#969696","primaryTextColor":"#111111","lineColor":"#111111","clusterBkg":"#F1F1F1","clusterBorder":"#929292","tertiaryColor":"#F1F1F1"}}}%%
flowchart TB
    N01["设备上电或重新上电"]
    N02["板载软件自动加载"]
    N03["检查可检测的板卡<br/>接口与通信状态"]
    N04{"自检结果正常？"}
    N05["形成正常自检结果"]
    N06["形成异常状态信息"]
    N07{"通信链路可用？"}
    N08["经TTL与以太网<br/>通知上位机"]
    N09["等待通信链路恢复"]
    N01 --> N02
    N02 --> N03
    N03 --> N04
    N04 -->|"正常"| N05
    N04 -->|"异常"| N06
    N05 --> N07
    N06 --> N07
    N07 -->|"可用"| N08
    N07 -->|"不可用"| N09
    classDef process fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef rounded fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef database fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef decision fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    classDef terminal fill:#F7F7F7,stroke:#969696,color:#111111,stroke-width:1.5px;
    class N01,N02,N03,N05,N06,N08,N09 process;
    class N04,N07 decision;
```

图 自检、状态上报与异常恢复功能流程图
