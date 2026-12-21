"""Interview question generator.

Builds an interview / screening guide (questions + model answers) from a requirement and,
optionally, a candidate. It uses a built-in question bank keyed by skill. Skills that are not
in the bank still get a sensible generic question. To add skills, append lines to SKILL_BANK:

    Skill name|Question|What a good answer covers|Follow-up for senior candidates
"""
import re

SKILL_BANK = r"""
Embedded C|How do you use volatile, const and bit-fields when writing register-level code?|volatile stops the compiler caching hardware registers or ISR-shared variables; const marks read-only data and can place it in flash; bit-fields are compiler dependent so masks and shifts are safer for portable register access.|How would you share a flag between an ISR and the main loop safely?
C++|When would you choose C++ over C for firmware or application code, and which features do you avoid?|Classes, RAII and templates give safer abstractions at no runtime cost; avoid exceptions, RTTI and dynamic allocation on constrained targets; use constexpr and fixed-size containers.|Explain RAII with a resource you managed in a real project.
RTOS|Explain tasks, priorities and how you avoid priority inversion.|Preemptive scheduling runs the highest-priority ready task; priority inversion happens when a low task holds a mutex a high task needs; fix with priority inheritance or ceiling and short critical sections.|How do you size task stacks and detect overflow?
CAN|How does CAN arbitration work and what happens on a bus error?|Lower identifier wins non-destructively through dominant bits; nodes detect errors with CRC, bit, stuff and form checks, send error frames, and error counters can push a node to bus-off.|How would you debug intermittent CAN message loss?
Microcontrollers|Walk me through bringing up a new microcontroller board.|Check power and clocks, connect the debug probe or bootloader, configure clock tree and GPIO, test UART output, then peripherals and interrupts, verifying against the datasheet and reference manual.|How do you choose between polling, interrupts and DMA?
Git|How do you resolve a merge conflict and keep history clean?|Pull latest, resolve conflicts file by file, build and test, then commit; use feature branches, small commits and rebase or squash according to team policy.|When would you use cherry-pick or revert instead of reset?
Unit Testing|How do you unit test code that depends on hardware or external services?|Isolate behind interfaces, use mocks or stubs, cover boundary and error cases, keep tests fast and repeatable, and treat coverage as a guide rather than a goal.|What makes a test brittle and how do you avoid it?
AUTOSAR|Describe the Classic AUTOSAR layers and what the RTE does.|Application layer, RTE, basic software (services, ECU abstraction, microcontroller abstraction) and MCAL; the RTE connects software components to each other and to basic software through generated interfaces.|How are ports and runnables mapped to OS tasks?
Vector DaVinci|How do you configure a communication stack in DaVinci Configurator?|Import the ECU extract or DBC, configure CAN driver, interface, PduR and Com, map signals to I-PDUs, validate, generate code and integrate it into the build.|How do you resolve configuration validation errors?
Software Architecture|How do you decide module boundaries and document an architecture?|Separate by responsibility and rate of change, define interfaces and dependencies, consider performance and safety constraints, and record decisions in views reviewed with the team.|Describe an architecture decision you reversed and why.
UDS Diagnostics|Name common UDS services and explain a typical diagnostic session.|0x10 session control, 0x22 read data, 0x2E write data, 0x19 read DTC, 0x27 security access, 0x31 routine control; the tester opens a session, authenticates if needed, then reads or writes data.|What are negative response codes 0x31 and 0x78 telling you?
ADAS|Explain how ADAS features such as AEB or lane keeping are validated.|Requirements-based tests on SIL, HIL and vehicle; scenario coverage including edge cases; KPIs such as false positives and misses; traceability to safety goals.|How do you build a scenario catalogue for validation?
Test Automation|How do you decide what to automate and how to structure a framework?|Automate stable, repeatable, high-value tests; use a layered framework with reusable keywords, separated test data, reporting and CI execution.|How do you handle flaky tests?
Python|How do you structure a Python script or service for maintainability?|Modules and functions, type hints, virtual environments, logging, pytest tests and explicit error handling; avoid global state.|Explain generators and when you use them.
CANoe|How do you build and run an automated test in CANoe?|Create the configuration with a database and simulated nodes, write test cases in CAPL or vTESTstudio, run them in a test module and review the report.|How do you simulate missing ECUs on a bus?
Sensor Fusion|Why fuse radar and camera data and what are the challenges?|Camera gives classification, radar gives range and velocity; fusion improves robustness but needs time synchronisation, calibration, coordinate alignment and handling of conflicting detections.|How would you evaluate tracking quality?
Requirements Traceability|How do you keep requirements, tests and results traceable?|Unique IDs, links from requirement to test case to result in a tool, coverage reports and impact analysis when requirements change.|How do you handle a requirement change late in the cycle?
Test Planning|What goes into a test plan for a new feature?|Scope, risks, test levels, environments, entry and exit criteria, schedule, resources and how results and defects are reported.|How do you prioritise tests when time is short?
Java|Explain how HashMap works and how it differs from ConcurrentHashMap.|Buckets chosen by hash with collision handling and resizing; HashMap is not thread safe while ConcurrentHashMap supports concurrent access with fine-grained locking or CAS.|How do you diagnose a memory leak in a Java service?
Spring Boot|How do auto-configuration and dependency injection work in Spring Boot?|Starters and conditional beans configure defaults from the classpath and properties; the container injects dependencies by type so components stay loosely coupled and testable.|How do you secure a REST endpoint in Spring?
React|When do you use state, props and hooks such as useEffect, and how do you avoid unnecessary renders?|Props pass data down, state is local and triggers renders; useEffect syncs with outside systems with correct dependencies; memoisation and stable keys limit re-renders.|How do you manage shared state across components?
REST APIs|What makes a good REST API design?|Resource-oriented URLs, correct verbs and status codes, idempotent PUT and DELETE, pagination, versioning, consistent errors, authentication and documentation such as OpenAPI.|How would you design pagination for large results?
SQL|Explain the join types and how you would speed up a slow query.|Inner, left, right and full joins; read the execution plan, add or fix indexes, avoid unnecessary columns, and rewrite subqueries or filters.|When does an index hurt performance?
Microservices|What are the trade-offs of microservices compared with a monolith?|Independent deployment and scaling versus network latency, distributed data consistency, observability and operational overhead; worth it when domains and teams are clearly separable.|How do you handle a failing downstream service?
MQTT|Explain MQTT QoS levels and retained messages.|QoS 0 at most once, 1 at least once, 2 exactly once; a retained message stores the last value per topic for new subscribers; last will signals unexpected disconnects.|How would you design topics for thousands of devices?
AWS IoT|How do devices connect securely to AWS IoT Core?|X.509 certificates and policies per device, TLS with MQTT, the thing registry, rules engine to route data and device shadow for state.|How do you rotate device certificates at scale?
Docker|Explain the difference between an image and a container and how you keep images small.|An image is a read-only template and a container is a running instance; use multi-stage builds, slim base images and keep secrets and unnecessary files out of layers.|How do you persist data from a container?
Linux|How do you troubleshoot a Linux service that keeps crashing?|Check systemd status and journalctl, resource use with top and df, permissions, ports with ss and recent changes, then reproduce with debug logging.|How do you find which process holds a port?
Edge Computing|Why process data at the edge instead of the cloud?|Lower latency, reduced bandwidth and cost, offline operation and privacy; needs device management, secure updates and a sync strategy.|How do you update edge devices safely?
Spark|How does Spark execute a job and how do you tune a slow one?|The driver builds a DAG of stages and tasks run on executors; tune partitioning, avoid skew and wide shuffles, cache wisely and prefer built-in functions.|What causes data skew and how do you fix it?
Airflow|How do you design reliable Airflow DAGs?|Idempotent tasks, retries and alerts, clear dependencies, small tasks, parameterised dates, sparing use of sensors and backfill support.|How do you handle a failed task in the middle of a DAG?
ETL|How do you make an ETL pipeline reliable and re-runnable?|Idempotent loads, incremental extraction with watermarks, validation and reconciliation checks, error handling, logging and monitoring.|How do you handle late-arriving or bad data?
Azure Data Factory|Explain pipelines, activities and integration runtimes in ADF.|Pipelines group activities such as copy and data flows; linked services define connections; integration runtimes provide compute, including self-hosted for on-premises sources.|How do you parameterise pipelines for many tables?
Data Modelling|Compare star schema and normalised models.|Star schema uses facts and dimensions for fast analytics; normalised models reduce redundancy for transactions; choose by workload and handle slowly changing dimensions.|How do you model a slowly changing dimension?
PostgreSQL|How do you diagnose and fix a slow PostgreSQL query?|EXPLAIN ANALYZE, check missing indexes and statistics, vacuum and bloat, query rewrite and configuration such as work_mem.|When would you choose a partial or GIN index?
JUnit|How do you write maintainable JUnit tests with mocks?|Arrange-act-assert, one behaviour per test, Mockito for dependencies, parameterised tests and meaningful names and assertions.|How do you test code that uses time or randomness?
AWS|Which AWS services would you use for a scalable web application and why?|Compute (EC2, ECS, Lambda), storage (S3, RDS), load balancing and autoscaling, VPC with private subnets, least-privilege IAM and CloudWatch monitoring.|How do you design for multi-AZ high availability?
Solution Architecture|How do you turn business requirements into a solution design?|Clarify functional and non-functional needs, compare options with trade-offs, choose components, document with diagrams and validate with stakeholders and a proof of concept.|How do you estimate cost and risk for the chosen design?
Terraform|How do you manage Terraform state and environments safely?|Remote state with locking, modules, separate workspaces or directories per environment, plan reviews in CI and no manual changes.|How do you import existing resources?
Kubernetes|Explain pods, deployments and services and how a rolling update works.|A pod runs containers, a Deployment manages replicas and updates, a Service gives stable access; rolling updates replace pods gradually with readiness probes to avoid downtime.|How do you debug a pod in CrashLoopBackOff?
Networking|Explain what happens when you open a website, from DNS to TCP.|DNS resolves the name, TCP handshake and TLS negotiation, HTTP request through routers and load balancers, server response; know subnets, routing and firewalls.|How would you troubleshoot intermittent packet loss?
Cloud Security|What are the key controls to secure a cloud workload?|Least-privilege IAM, network segmentation, encryption at rest and in transit, secrets management, logging and monitoring, patching and compliance checks.|How do you detect and respond to leaked credentials?
SCADA|Describe the architecture of a SCADA system and its data flow.|Field devices and RTUs or PLCs, communication network and protocols, SCADA servers with a historian and HMI clients; polling or event reporting, alarms and control commands with security.|How do you handle loss of communication to a remote site?
PLC Programming|How do you structure a PLC program and test it before commissioning?|Modular blocks in IEC 61131-3 languages, clear tags and interlocks, simulation or FAT, and handling of fault and safe states.|How do you debug a machine that stops intermittently?
Modbus|Explain Modbus RTU versus TCP and the common register types.|RTU is serial with CRC and master-slave polling; TCP uses Ethernet on port 502; coils, discrete inputs, input and holding registers; watch byte order and address offsets.|How do you troubleshoot a device that does not respond?
IEC 61850|What are the key concepts of IEC 61850 in substations?|Standard data model of logical nodes, MMS client-server, GOOSE for fast peer messaging and sampled values; configured with SCL files (ICD, CID, SCD).|How do you test GOOSE messaging between IEDs?
Substation Automation|What does a substation automation system include and how do you commission it?|IEDs and protection relays, bay and station controllers, gateway to SCADA, time sync and network; commissioning covers point checks, interlocks, FAT and SAT.|How do you verify interlocking logic?
HMI Design|What principles do you follow when designing an operator HMI?|Clear hierarchy, consistent symbols, limited colour use, prioritised alarms, readable trends and safe confirmation of commands.|How do you reduce alarm floods?
Electrical Drawings|How do you read and verify a schematic and a single-line diagram?|Understand symbols and standards, trace power and control circuits, check ratings and protection, and compare drawings with the installation and revisions.|How do you manage drawing revisions on site?
Machine Learning|How do you choose and evaluate a model for a prediction problem?|Define the target and metric, build a baseline first, split train, validation and test properly, compare models, check overfitting and business impact.|How do you handle imbalanced classes?
Statistics|Explain p-value and confidence interval and when a result is significant.|A p-value is the probability of data at least this extreme under the null; a confidence interval gives a plausible parameter range; significance is not practical importance and depends on sample size and design.|How do you size an A/B test?
Scikit-learn|How do you build a leak-free pipeline in scikit-learn?|Use a Pipeline with preprocessing and model, fit transformers on training folds only, and run cross-validation and grid search on the whole pipeline.|How do you persist and version a model?
Feature Engineering|Give examples of features you engineered and how you validated them.|Domain-driven aggregates, lags and ratios, encoding categories, scaling and missing-value handling; validate with importance, ablation and avoiding target leakage.|How do you detect leakage?
Data Visualisation|How do you choose the right chart and avoid misleading visuals?|Match the chart to the question (trend, comparison, distribution), honest axes, minimal clutter, consistent colours and clear labels for the audience.|How do you present uncertainty to business users?
SAP ABAP|Explain internal tables and how you optimise ABAP database access.|Standard, sorted and hashed tables; select only needed fields, avoid SELECT in loops, use FOR ALL ENTRIES carefully or joins, and push logic to the database.|How do you find a performance bottleneck in an ABAP program?
ABAP OOP|How do you apply object-oriented design in ABAP?|Classes, interfaces and inheritance, encapsulation, class-based exceptions and testability through dependency inversion.|When do you use an interface instead of inheritance?
CDS Views|What are CDS views and how are they used with OData?|Data definitions on the database with annotations, associations and access control, exposed through OData for Fiori with calculations pushed down.|How do you implement authorisation in CDS?
OData|How do you expose and consume data using OData in SAP?|Service definition and binding on CDS or SEGW, entity sets, query options such as $filter and $top, CRUD operations and testing in the gateway client.|How do you handle large result sets and paging?
SAP Fiori|How is a Fiori app structured and how do you customise it?|SAPUI5 with MVC, manifest and OData model, launchpad tiles and roles, and extension points that avoid modifying standard code.|How do you debug a Fiori app that does not load data?
Debugging|Describe your approach to debugging a hard-to-reproduce defect.|Gather logs and steps, reproduce, narrow the scope by bisecting, use the debugger or tracing, fix the root cause and add a regression test.|Tell me about the toughest bug you fixed.
Selenium|How do you make Selenium tests stable?|Explicit waits instead of sleeps, reliable locators, page object model, independent test data, and parallel CI runs with screenshots on failure.|How do you handle dynamic elements and iframes?
TestNG|How do you use TestNG groups, data providers and listeners?|Groups for suites, DataProvider for parameterised tests, dependsOnMethods sparingly, listeners for reporting and retry, and parallel execution in testng.xml.|How do you configure parallel execution safely?
API Testing|What do you verify when testing a REST API?|Status codes, response schema and data, error handling, authentication, boundary values, idempotency and performance, automated in CI.|How do you test an API that depends on other services?
Postman|How do you use Postman for automated API testing?|Collections with environments and variables, pre-request scripts, test assertions, data-driven runs and Newman in CI.|How do you chain requests that depend on a token?
CI/CD|Describe a CI/CD pipeline you built and its quality gates.|Build, unit tests, static analysis, artifact storage, deploy to environments, automated tests, approvals and rollback; fast feedback and secure secrets handling.|How do you reduce pipeline duration?
Welding Processes|Compare MIG, TIG and stick welding and when you choose each.|MIG (GMAW) is fast and good for production, TIG gives precise high-quality welds on thin or critical work, stick (SMAW) is versatile outdoors; consider material, position, thickness and quality.|How do heat input and travel speed affect the weld?
WPS/PQR|Explain the difference between WPS and PQR and how a procedure is qualified.|The WPS is the written procedure with essential variables and the PQR is the test record proving it; qualify by test coupon, NDT and mechanical tests per the code, and requalify when essential variables change.|What is an essential variable?
ASME Section IX|What does ASME Section IX cover?|Qualification of welding procedures and of welders or operators; essential, supplementary essential and non-essential variables; and test requirements for acceptance.|When does a change need a new PQR?
GMAW/FCAW|What are the differences between GMAW and FCAW and their key parameters?|GMAW uses solid wire with shielding gas, FCAW uses flux-cored wire with or without gas and higher deposition; control voltage, wire feed speed, stickout and gas flow.|How do you reduce porosity in FCAW?
Metallurgy|How does welding affect the heat-affected zone and how do you prevent cracking?|Thermal cycles change grain structure and hardness; control preheat, interpass temperature, heat input and hydrogen, and apply post-weld heat treatment where required.|What is carbon equivalent and why does it matter?
NDT|Compare the common NDT methods used for welds.|Visual, penetrant and magnetic particle for surface defects; ultrasonic and radiography for internal defects; choose by material, defect type, access and code.|When is UT preferred over RT?
Welding Inspection|What do you check before, during and after welding?|Before: drawings, material, fit-up, WPS and welder qualification; during: parameters, preheat and interpass; after: visual, dimensions and NDT, with records and acceptance criteria.|What are common weld defects and their causes?
SolidWorks|How do you structure a SolidWorks assembly for easy modification?|Capture design intent with sketches and relations, choose top-down or bottom-up as suited, use configurations, mate without over-defining and control references.|How do you fix rebuild errors in a large assembly?
GD&T|Explain datums and the difference between position and flatness.|Datums set the reference frame; flatness controls the form of one surface without datums; position locates features relative to datums within a tolerance zone, with material condition modifiers.|How do you do a tolerance stack-up for an assembly?
AutoCAD|How do you set up an AutoCAD drawing for manufacturing release?|Correct units and layers, dimension styles, title block, tolerances and notes, plot styles and revision control.|How do you use blocks and xrefs effectively?
Sheet Metal Design|What do you consider when designing sheet-metal parts?|Material and thickness, bend radius and K-factor, minimum flange and hole-to-edge distances, relief cuts, nesting and cost.|How do you account for springback?
Product Design|How do you take a product from concept to release?|Requirements, concepts and selection, detailed design, prototype and testing, design for manufacture, documentation and design reviews.|Describe a design change you made after testing.
BOM Management|How do you keep BOMs accurate across engineering and manufacturing?|Single source in PLM or ERP, controlled revisions and change orders, clear part numbering, alternates and reconciliation of EBOM and MBOM.|What happens when a part becomes obsolete?
DFM|Give examples of design-for-manufacture decisions you made.|Reduce part count, standardise features, specify tolerances the process can hold, simplify assembly and consult manufacturing early.|How do you balance cost and performance?
Siemens TIA Portal|How do you structure a project in TIA Portal?|Hardware configuration, tag tables, function blocks and data blocks, libraries, HMI integration and online diagnostics with version control.|How do you migrate or upgrade a PLC program?
HMI|What makes an HMI screen effective for operators?|Simple layout, clear status and alarms, consistent navigation and faceplates, and safe operation with proper user access.|How do you test HMI screens before commissioning?
Servo Drives|How do you tune and commission a servo axis?|Set motor and encoder data and safe limits, home the axis, tune current, velocity and position loops, check following error and test motion profiles.|How do you diagnose oscillation or noise?
Industrial Networks|Compare PROFINET, EtherNet/IP and Modbus TCP.|All are Ethernet based; PROFINET (Siemens) supports real-time and IRT, EtherNet/IP uses CIP (Rockwell), Modbus TCP is simple request-response; choose by ecosystem and performance.|How do you troubleshoot a lost I/O device?
Electrical Panel Design|What are the key steps in designing a control panel?|Load calculation, component and protection selection, wiring and grounding, layout for heat and access, drawings and standards compliance such as IEC.|How do you size a circuit breaker and cable?
Commissioning|How do you plan and carry out machine commissioning?|Pre-checks, safety tests, I/O and loop checks, functional tests, FAT and SAT documentation, punch list and operator training before handover.|Tell me about a commissioning problem you solved on site.
Quality Management|How do you build quality management into daily operations?|Defined processes and responsibilities, inspection and control plans, audits, corrective and preventive actions, KPIs and management review.|How do you drive quality ownership on the shop floor?
ISO 9001|What are the main requirements of ISO 9001 and how do audits work?|Context, leadership, planning, support, operation, evaluation and improvement; internal and external audits check conformity with evidence and findings lead to corrective actions.|How do you prepare for a surveillance audit?
SPC|How do you use control charts and what do they tell you?|Plot process data over time against control limits, separate special causes from common-cause variation and use Cp and Cpk for capability.|What do you do when points fall outside the limits?
FMEA|Explain how to perform an FMEA and set priorities.|List failure modes, effects, causes and controls; rate severity, occurrence and detection; prioritise by RPN or action priority and track actions.|Why is RPN criticised and what is the alternative?
8D Problem Solving|Describe the 8D process with an example.|Team, problem description, containment, root cause, corrective action, implementation, prevention and recognition; verify effectiveness with data.|How do you verify a root cause?
Root Cause Analysis|Which RCA tools do you use and when?|5 Whys for simple chains, fishbone for categories, Pareto to prioritise and fault tree for complex failures; confirm with data and evidence.|How do you avoid stopping at a symptom?
Supplier Audits|How do you plan and run a supplier audit?|Define scope and criteria, review documents, audit the process on site, record findings with evidence, agree corrective actions and follow up.|How do you handle a supplier that repeatedly fails?
Demand Planning|How do you build and improve a demand forecast?|Use history, seasonality and market inputs, statistical methods, measure accuracy (MAPE, bias) and collaborate with sales.|How do you forecast a new product?
SAP MM|Walk me through procure-to-pay in SAP MM.|Purchase requisition, PO, goods receipt, invoice verification and payment, with master data, release strategies and three-way match.|How do you handle a GR/IR difference?
Inventory Management|How do you balance stock levels and service?|Safety stock, reorder points, ABC analysis, cycle counts and review of slow movers.|How do you reduce excess inventory?
MRP|How does MRP work and what inputs does it need?|It uses demand, BOM, stock, lead times and lot sizes to calculate planned orders and depends on accurate master data and parameters.|How do you handle MRP exception messages?
Excel|Which Excel functions and features do you use for analysis?|XLOOKUP or INDEX-MATCH, SUMIFS, pivot tables, Power Query, data validation and charts; keep models structured and checked.|How do you audit a spreadsheet for errors?
Supplier Management|How do you evaluate and develop suppliers?|Scorecards on quality, delivery, cost and responsiveness, regular reviews, risk assessment and improvement plans.|How do you negotiate when a supplier raises prices?
Procurement|Describe how you run a sourcing event and secure savings.|Define specifications, shortlist suppliers, run an RFQ, evaluate total cost, negotiate, contract, and track savings and compliance.|How do you handle single-source parts?
Equipment Commissioning|What are your steps for commissioning equipment at a customer site?|Site readiness, installation checks, power and safety verification, functional tests, training, handover documents and customer sign-off.|How do you handle a customer who is not ready on site?
Troubleshooting|How do you troubleshoot a machine that has stopped?|Safety first, gather symptoms and alarms, check recent changes, isolate by half-splitting, test power, signals and mechanics, then repair and verify.|Describe a fault that took you a long time to find.
Welding Equipment|How do you set up and maintain welding power sources and wire feeders?|Correct polarity, cable and gas connections, consumables and liners, parameter setup, regular cleaning and checks of earth connections and gas flow.|What causes an unstable arc?
Preventive Maintenance|How do you build a preventive maintenance plan?|List assets and criticality, define tasks and frequency from manuals and history, schedule, record in a system and review failures to adjust.|How do you measure PM effectiveness?
Customer Support|How do you handle an angry customer whose machine is down?|Listen, acknowledge, gather facts, set expectations, fix or escalate with regular updates, and follow up to prevent recurrence.|Give an example of turning a difficult customer around.
Electrical Fundamentals|Explain Ohm's law, three-phase power and basic electrical safety checks.|V equals I times R; three-phase gives constant power delivery with line and phase voltages; always isolate, lock out, verify dead and use the correct PPE.|How do you check phase sequence and why does it matter?
Service Reporting|What should a good service report contain?|Customer and equipment details, problem, findings, work done, parts used, time, recommendations and sign-off, written clearly and promptly.|How do you capture recurring issues for engineering?
Float Glass Process|Describe the float glass process steps and critical control points.|Batch melting in the furnace, forming on a molten tin bath, annealing in the lehr and cutting; control temperature profile, bath atmosphere, thickness and defects such as bubbles or stones.|What causes optical distortion?
Process Optimisation|How do you approach improving yield on a production line?|Baseline with data, find the largest loss with Pareto, find root cause, trial changes under control, standardise and monitor.|How do you run a safe process trial?
Furnace Operations|What are the key parameters in furnace operation?|Temperature profile, fuel and air ratio, glass level, pull rate, refractory condition and emissions; stable operation avoids defects and wear.|How do you manage a furnace near the end of its campaign?
Six Sigma|Explain DMAIC with a project you led.|Define, measure, analyse, improve, control; use data and statistical tools to reduce variation, with results sustained by control plans.|What is the difference between Green Belt and Black Belt scope?
Production Planning|How do you create and adjust a production plan?|Balance demand and capacity, material availability, changeovers and priorities; review regularly, communicate changes and track adherence.|How do you respond to an urgent order?
Production Management|How do you manage output, quality and people on a shift?|Clear targets, daily management routines, quick escalation of problems, safety first, coaching and KPI tracking.|How do you handle repeated downtime?
Gypsum Board Manufacturing|Describe the key stages of gypsum board manufacturing.|Calcining gypsum to stucco, mixing slurry with additives, forming between paper liners, setting, drying and cutting; control moisture, weight and bond.|What causes board weight variation?
Team Leadership|How do you lead a team through a difficult target?|Set clear goals, understand individual strengths, remove blockers, give feedback and recognition, stay visible and handle conflict early.|Tell me about a time you managed poor performance.
Lean Manufacturing|Which lean tools have you applied and with what result?|5S, value stream mapping, kanban, SMED, standard work and kaizen to cut waste in time, inventory and defects, with measured gains.|How do you sustain a lean improvement?
5S|What are the five S and how do you sustain them?|Sort, set in order, shine, standardise, sustain; use audits, ownership by area and visual management.|How do you get operators to keep it going?
Shift Management|How do you run a smooth shift handover?|A structured handover on status, issues, safety, quality and plan, supported by a written log and a walk-through.|What do you do when the next shift is short-staffed?
OEE|How is OEE calculated and how do you improve it?|Availability times performance times quality; find the largest loss category and reduce downtime, speed loss or defects with targeted actions.|What is a good OEE target and why?
Materials Science|How do structure and processing affect material properties?|Composition and microstructure govern strength, hardness and thermal behaviour; heat treatment and processing change them; link choices to the application.|Give an example of a material selection trade-off.
Experimental Design|How do you design experiments to test a new formulation?|Define hypothesis and response, choose factors and levels, use DOE with replication and randomisation, analyse statistically and confirm results.|Why use DOE instead of one factor at a time?
XRD|What can X-ray diffraction tell you and what are its limits?|It identifies crystalline phases, lattice parameters and crystallite size; it is limited for amorphous materials and needs sample preparation and reference databases.|How do you identify phases in a mixture?
SEM|What does SEM provide for materials analysis?|High-resolution surface imaging and, with EDS, elemental analysis; needs sample preparation and conductive coating for non-conductors.|How do you choose between SE and BSE modes?
Technical Reporting|How do you write a technical report for decision makers?|Clear objective, method, data, conclusion and recommendation; summary first, visuals and traceable references.|How do you present inconclusive results?
Product Development|How do you move a material or product from lab to production?|Define requirements, run lab trials, pilot scale-up, risk assessment, process window, plant trials and handover with documentation.|What typically goes wrong in scale-up?
SAP FICO|Explain the key integration points between FI and CO in SAP.|Postings to cost elements update controlling; cost centres, profit centres and internal orders link the two, with reconciliation of FI and CO and settlement of orders.|How do you handle a period-end reconciliation difference?
S/4HANA Finance|What changed in finance with S/4HANA?|The universal journal (ACDOCA) merges FI and CO, with real-time reporting, a simplified data model, Fiori apps, new asset accounting and business partner.|How does migration affect existing customisation?
GL Accounting|Describe how you set up and manage the general ledger.|Chart of accounts, account groups, posting periods, clearing, document types and parallel ledgers with reconciliation.|How do you manage foreign currency valuation?
Accounts Payable|Walk me through the vendor invoice cycle and its controls.|Invoice receipt, three-way match, approval, payment run, controls for duplicates and bank-detail changes, and reconciliation.|How do you handle a blocked invoice?
Asset Accounting|How are assets created, depreciated and retired?|Asset class, acquisition via PO or manually, depreciation areas and keys, periodic depreciation run, transfer and retirement with gains or losses.|How do you handle assets under construction?
Financial Closing|What does your month-end close checklist include?|Accruals, depreciation, reconciliations, intercompany, foreign currency valuation, closing periods and reporting, with timelines and sign-offs.|How have you shortened a close?
Controlling|How do you set up cost centre and profitability reporting?|Cost centre hierarchy, allocation cycles, internal orders, profit centres, budgeting and variance analysis.|How do you design allocation cycles?
EHS Management|How do you build an effective EHS programme in a plant?|Leadership commitment, risk assessment, procedures and training, incident reporting, audits and KPIs, with continuous improvement.|How do you improve near-miss reporting?
ISO 45001|What does ISO 45001 require and how do you audit against it?|An OH&S management system with hazard identification, legal compliance, worker participation, objectives, controls, audits and management review.|What is the role of worker consultation?
Risk Assessment|Explain how to carry out a workplace risk assessment.|Identify hazards and who is at risk, evaluate likelihood and severity, apply the hierarchy of controls, document and review.|Give the hierarchy of controls with an example.
Incident Investigation|How do you investigate a workplace incident?|Secure the scene and treat injuries, collect evidence and statements, find root causes rather than blame, set corrective actions, share lessons and verify.|How do you handle an incident caused by human error?
Safety Audits|How do you plan and conduct a safety audit?|Build a checklist from legal and company standards, walk the area, observe behaviour and documents, record findings with a risk rating and track closure.|How do you prioritise findings?
Environmental Compliance|What environmental compliance duties apply to a plant?|Consents and emission limits, waste and effluent management, monitoring and statutory reporting, and audits.|How do you manage hazardous waste?
Emergency Preparedness|How do you plan and test emergency response?|Scenarios, roles, alarms, assembly points, drills, first aid and external coordination, with reviews after each drill.|What did you improve after a drill?
Predictive Maintenance|How does predictive maintenance differ from preventive maintenance?|It uses condition data such as vibration, temperature or oil analysis to act before failure instead of fixed intervals; needs sensors, baselines and thresholds.|Which assets justify predictive monitoring?
Mechanical Maintenance|Describe diagnosing and repairing a failing rotating machine.|Check noise, vibration, temperature and alignment, inspect bearings, seals and lubrication, repair or replace, and verify after restart.|How do you perform shaft alignment?
PLC Basics|How do you read ladder logic and trace an output that will not energise?|Follow the rung conditions, check inputs, interlocks and forced values online, then wiring and the field device.|What is the difference between NO and NC contacts in logic and in the field?
Hydraulics|Explain how a hydraulic circuit works and its common faults.|Pump, relief valve, directional valves and actuators; faults include low pressure from wear or leaks, overheating and contamination; use gauges and keep oil clean.|How do you troubleshoot slow cylinder movement?
Pneumatics|How do you troubleshoot a pneumatic system?|Check supply pressure, filters and regulators, leaks, valves, actuators and tubing; verify with gauges and listen for leaks.|How do you find an air leak efficiently?
CMMS|How do you use a CMMS to improve maintenance?|Asset register, work orders, PM schedules, spares and history; KPIs such as MTBF, MTTR and backlog guide improvement.|How do you make sure technicians record data accurately?
Communication|How do you explain a technical issue to a non-technical stakeholder?|Know the audience, lead with impact and recommendation, use simple language and examples, and confirm understanding.|Give an example of a misunderstanding you resolved.
MISRA C|Why is MISRA C used and how do you handle rule deviations?|It restricts risky C constructs for safety and portability; use static analysis, fix violations and record justified deviations with approval.|Give an example of a rule you found hard to follow.
ISO 26262|What is ASIL and how does it influence development?|Automotive safety integrity level from hazard analysis (severity, exposure, controllability) that sets the rigour of design, verification and documentation.|How do you decompose an ASIL requirement?
Jenkins|How do you set up a Jenkins pipeline for a project?|Jenkinsfile with stages for build, test and deploy, agents, credentials management, artifacts and notifications.|How do you scale Jenkins builds?
Kafka|Explain topics, partitions and consumer groups in Kafka.|Topics are split into partitions for parallelism and ordering per partition; consumer groups share partitions; offsets track progress and replication gives durability.|How do you achieve exactly-once processing?
Databricks|How do you use Databricks for data engineering?|Notebooks and jobs on clusters, Delta Lake for ACID tables, medallion layers, scheduling and cost control through cluster policies.|How do you optimise a slow Delta table?
PyTorch|How do you structure a PyTorch training loop?|Dataset and DataLoader, model, loss and optimiser, forward and backward passes with zero_grad, validation each epoch, checkpoints and GPU handling.|How do you debug a model that is not learning?
NLP|Which NLP approaches have you used for text classification?|Preprocessing, embeddings or transformers fine-tuned on labelled data, evaluation with precision, recall and F1, and error analysis.|How do you handle very little labelled data?
Power BI|How do you build a reliable Power BI report?|Clean data model, relationships and DAX measures, performance tuning, row-level security and refresh scheduling.|How do you optimise a slow dashboard?
Cypress|What are the strengths and limits of Cypress for UI testing?|Fast, automatic waiting and good debugging in the browser; limited multi-tab and cross-origin support; use fixtures and stubbing for stable tests.|How do you stub network calls?
JMeter|How do you design a load test in JMeter?|Realistic user scenarios, thread groups, ramp-up, assertions, parameterised data, listeners kept light, and analysis of response time and error rate.|How do you identify the bottleneck from the results?
MLOps|What does a production ML pipeline need beyond training?|Versioned data and models, automated retraining and deployment, monitoring for drift and performance, and reproducibility.|How do you detect data drift?
Kaizen|Describe a kaizen improvement you led.|Spot a waste, involve the team, small tested change, measure the result, standardise and share.|How do you keep kaizen going after the first win?
TPM|What are the pillars of TPM and how do you start?|Autonomous maintenance, planned maintenance, focused improvement, quality maintenance, training and safety; begin with cleaning and basic conditions on a pilot line.|How do you involve operators in autonomous maintenance?
PPAP|What is included in a PPAP submission?|Design records, process flow, PFMEA, control plan, measurement system analysis, dimensional results, material tests and the part submission warrant.|When is a new PPAP required?
Robotic Welding|What do you consider when setting up a robotic welding cell?|Fixtures and part access, torch and wire feed, program teaching and offsets, seam tracking, safety guarding and cycle-time balancing.|How do you maintain weld quality across batches?
SAP PM|How is maintenance managed in SAP PM?|Functional locations and equipment, notifications, work orders, maintenance plans and cost settlement, with history for analysis.|How do you link preventive plans to schedules?
Vibration Analysis|How do you use vibration data to find machine faults?|Measure with accelerometers, read spectra for imbalance, misalignment, bearing defects and looseness, and compare with baselines and alarm limits.|How do you recognise a bearing defect frequency?
Lean|Which lean practices have you applied and with what results?|Flow, pull, waste removal and standard work with measured gains in lead time, inventory and quality.|How do you choose the first improvement?
Safety Management|How do you embed safety in daily production?|Visible leadership, toolbox talks, near-miss reporting, risk controls and audits, with accountability on the floor.|How do you respond to unsafe behaviour from an experienced operator?
Minitab|How do you use Minitab for process analysis?|Capability analysis, control charts, hypothesis tests, regression and DOE with correct interpretation of the output.|How do you decide which test to apply?
Azure|Which Azure services would you use to host and secure a web application and why?|App Service or AKS for compute, Azure SQL or Cosmos DB for data, Key Vault for secrets, virtual networks with private endpoints, Entra ID for identity, and Monitor with Application Insights.|How do you design for regional failover?
Agile|How do you work within a Scrum team and handle changing requirements?|Sprint planning, daily stand-ups, backlog refinement, reviews and retrospectives; keep scope visible, negotiate priorities with the product owner and deliver small increments.|How do you handle a mid-sprint scope change?
""".strip()

ALIASES = {"cicd": "ci/cd", "ci cd": "ci/cd", "springboot": "spring boot", "k8s": "kubernetes",
           "reactjs": "react", "react.js": "react", "postgres": "postgresql", "restful apis": "rest apis",
           "rest api": "rest apis", "ms excel": "excel", "tia portal": "siemens tia portal", "fiori": "sap fiori", "robot welding": "robotic welding"}


def _load_bank():
    bank = {}
    for line in SKILL_BANK.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 4 and all(parts):
            bank[parts[0].lower()] = {"skill": parts[0], "q": parts[1], "a": parts[2], "f": parts[3]}
    return bank


BANK = _load_bank()


def level_for(years: float) -> str:
    return "junior" if years < 3 else "mid" if years < 6 else "senior" if years < 10 else "lead"


def _lookup(skill: str):
    k = re.sub(r"\s+", " ", skill.strip().lower())
    return BANK.get(ALIASES.get(k, k))


def _generic(skill: str):
    return {
        "skill": skill,
        "q": f"Tell me about your hands-on experience with {skill}. What have you built or solved with it?",
        "a": (f"The candidate should define {skill} in their own words, describe a specific project and their personal "
              "contribution, name a real challenge and how they solved it, and quantify the outcome. Red flags: vague "
              "or purely theoretical answers, or inability to say what they personally did."),
        "f": f"What would you do differently the next time you use {skill}?",
    }


def _bullets(description: str):
    out = []
    for line in (description or "").splitlines():
        t = line.strip().lstrip("\u2022-* ").strip()
        low = t.lower()
        if not line.strip().startswith(("\u2022", "-", "*")) or len(t) < 12:
            continue
        if any(x in low for x in ("years of", "essential skills", "desirable skills", "equivalent")):
            continue
        out.append(t.rstrip("."))
    return out[:3]


def build_interview(req: dict, candidate: dict | None = None, level: str = "auto", max_skills: int = 10) -> dict:
    """req: title, customer, location, experience_years, skills, desirable_skills, description.
    candidate (optional): name, experience_years, matched (list), missing (list)."""
    title = req.get("title", "this role")
    essential = [s.strip() for s in (req.get("skills") or "").split(",") if s.strip()]
    desirable = [s.strip() for s in (req.get("desirable_skills") or "").split(",") if s.strip()]
    years = candidate["experience_years"] if candidate else (req.get("experience_years") or 0)
    lvl = level if level in ("junior", "mid", "senior", "lead") else level_for(years)
    senior = lvl in ("senior", "lead")
    counter = {"n": 0}

    def q(skill, question, answer, follow=None):
        counter["n"] += 1
        return {"id": f"q{counter['n']}", "skill": skill, "question": question, "answer": answer,
                "follow_up": follow if senior else None}

    sections = []
    who = f"{candidate['name']}" if candidate and candidate.get("name") else "the candidate"

    # 1. opening
    sections.append({"title": "Opening and role fit", "hint": "Warm-up and basic screening (about 5 minutes).", "questions": [
        q("Background", f"Walk me through your background and why you are interested in this {title} role"
          + (f" at {req['customer']}" if req.get("customer") else "") + ".",
          "A short, structured story focused on relevant experience; a clear link between past work and this role; "
          "genuine motivation beyond salary. Red flags: rambling, negativity about past employers, no knowledge of the role."),
        q("Experience", f"You have about {years} years of experience. Which responsibilities of this role have you already done?",
          "Specific examples matching the job description, with their own contribution and results. Probe for scope "
          "(team size, systems, volumes) and for responsibilities they have not done yet."),
        q("Logistics", f"What is your notice period, are you comfortable working from {req.get('location') or 'the job location'}, "
          "and what are your compensation expectations?",
          "Clear, consistent answers: notice period and any buy-out option, relocation or commute readiness, expectation "
          "within the approved range. Note any conflict with the hiring need."),
    ]})

    # 2. technical skills
    gaps, verify = [], []
    if candidate:
        miss = {m.lower() for m in candidate.get("missing", [])}
        gaps = [s for s in essential if s.lower() in miss]
        verify = [s for s in essential if s.lower() not in miss]
        chosen = (gaps + verify)[:max_skills]
    else:
        chosen = essential[:max_skills]
    if gaps:
        gq = []
        for s in [g for g in gaps if g in chosen]:
            e = _lookup(s) or _generic(s)
            gq.append(q(s, f"The resume does not mention {s}, which is essential for this role. Have you used it or something similar?",
                        "Listen for direct experience (ask for a concrete example) or close alternatives and how quickly the "
                        "candidate picked them up. An honest no with a realistic learning plan is better than bluffing. "
                        f"Test the basics with: {e['q']}  Good answer: {e['a']}",
                        e["f"]))
        sections.append({"title": "Gaps to probe (not on the resume)", "hint": f"Essential skills where {who} shows no evidence.", "questions": gq})
    core = []
    for s in [v for v in (verify if candidate else chosen) if v in chosen]:
        e = _lookup(s) or _generic(s)
        core.append(q(s, e["q"], e["a"], e["f"]))
    if core:
        sections.append({"title": "Verify essential skills" if candidate else "Essential skills",
                         "hint": "Technical depth for the must-have skills." + (" Skills below appear on the resume; check real depth." if candidate else ""),
                         "questions": core})
    extra = [d for d in desirable if d.lower() not in {c.lower() for c in chosen}][:3]
    if extra:
        dq = []
        for s in extra:
            e = _lookup(s) or _generic(s)
            dq.append(q(s, e["q"], e["a"], e["f"]))
        sections.append({"title": "Nice-to-have skills", "hint": "Not mandatory; use to separate similar candidates.", "questions": dq})

    # 3. scenarios from the job description
    bl = _bullets(req.get("description", ""))
    if bl:
        sections.append({"title": "Role scenarios (from the job description)", "hint": "Practical, job-specific discussion.", "questions": [
            q("Scenario", f'This role involves: "{b}". Tell me about similar work you have done and how you would approach it here.',
              "A concrete example with their own role, approach, tools, risks and measurable outcome, plus a sensible "
              "first-90-days plan for this job. Red flags: only generic statements, taking credit for team work without detail.",
              "What could go wrong with this work and how would you detect it early?") for b in bl]})

    # 4. behavioural
    beh = [
        q("Teamwork", "Tell me about a disagreement with a colleague or customer and how you resolved it.",
          "Use of STAR (situation, task, action, result): listens, stays factual, finds common ground, and reflects on the outcome."),
        q("Pressure", "Describe a time you had to meet a tight deadline with incomplete information.",
          "Prioritises, communicates risks early, makes explicit assumptions, delivers or renegotiates scope. Red flag: blames others."),
        q("Ownership", "Tell me about a mistake you made at work and what you changed afterwards.",
          "Takes responsibility, explains impact honestly, shows the corrective and preventive action taken."),
        q("Learning", "What is the most recent new skill or tool you learned, and how did you learn it?",
          "A recent, specific example with a self-driven learning method and a practical application."),
    ]
    if senior:
        beh.append(q("Leadership", "How do you mentor junior colleagues and handle someone who is underperforming?",
                     "Clear expectations, regular feedback, delegation with support, coaching rather than doing the work for them, and escalation when needed."))
    sections.append({"title": "Behavioural questions", "hint": "Ask for real examples; use STAR to assess the answers.", "questions": beh})

    total = sum(len(s["questions"]) for s in sections)
    return {"level": lvl, "total": total, "sections": sections}
