from app import local_ai

jd = """
Job Description ASIC Design Engineer

KEY RESPONSIBILITIES
Help develop the design and implementation of SoCs.
Micro-architecture design, RTL coding, synthesis, timing closure,
documentation of RTL blocks, performance and power optimization.
Work with FPGA engineers for early prototyping.
Support test program development and chip validation.

Qualifications:
8+ years of experience in RTL logic design, verification,
synthesis and timing optimization.
Proficient in micro-architecture specifications.
Expertise in Verilog and SoC integration.
Good understanding of assertions, coverage analysis,
RTL synthesis and timing closure.
Experience with PCIe, USB, Ethernet, DDR3/4, LPDDR,
I2C/I3C, SPI, SD/SDIO/eMMC and UART.
Experience with HAPS and Veloce FPGA emulation.
Fluency in Perl and Python.
Must have completed at least one tapeout.

Preferred:
Silicon bring-up and debug experience.
Bitbucket, Jenkins and JIRA.
"""

try:
    result, done = local_ai._call_ollama(jd, 90)
    print("OLLAMA SUCCESS")
    print("Done reason:", done)
    print("Skills returned:", len(result.get("skills", [])))
    for skill in result.get("skills", []):
        print(skill)
except Exception as exc:
    print("OLLAMA ERROR:", type(exc).__name__, str(exc))
