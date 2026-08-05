| **源文件** | **对应的配置项标识符** | **功能说明** |
| --- | --- | --- |
| `config/csci_components_SDD.md` | `SW-CMP-001` | 定义启动与自检处理模块，组织板载软件自动加载、启动自检、状态形成及外部输入有效性检查。 |
| `config/csci_components_SDD.md` | `SW-CMP-002` | 定义通信数据接入与分发模块，按数据用途接收、检查、路由并上报业务数据和状态信息。 |
| `config/csci_components_SDD.md` | `SW-CMP-003` | 定义 AIS 接收处理模块，完成 AIS 信息解析、结果检查和标准 AIVDM 数据形成。 |
| `config/csci_components_SDD.md` | `SW-CMP-004` | 定义导航数据与 AIS 发射处理模块，处理外部导航数据并形成 AIS 发射处理结果。 |
| `config/csci_components_SDD.md` | `SW-CMP-005` | 定义发射控制处理模块，检查发射开启或关闭指令并形成发射通道控制结果。 |
| `config/csci_components_SDD.md` | `SW-CMP-006` | 定义设备配置处理模块，接收、检查 IP 地址和名称等配置数据并形成配置结果。 |
| `config/software_design.md` | `SW-CMP-001～SW-CMP-006` | 描述板载设备软件和上位机侧配套配置软件的总体组成、模块职责、数据流及软硬件边界。 |
| `config/software_execution_scheme.md` | `SW-CMP-001～SW-CMP-006` | 描述各软件模块的输入、输出、处理逻辑、数据流转及异常处理约束。 |
| `config/function_design.md` | `SW-CMP-001～SW-CMP-006` | 描述电源启动、上位机通信、AIS 收发、导航输入、发射控制、设备配置和自检恢复等系统功能。 |
| `config/io_by_module.md` | `SW-CMP-001～SW-CMP-006` | 描述系统功能之间的输入输出数据类型、输入模块和输出模块关系。 |
| `config/detailed_interface_design.md` | `SW-CMP-002～SW-CMP-006` | 描述上位机以太网、内部 TTL、模块间数据流、射频处理及配置处理等接口边界。 |
