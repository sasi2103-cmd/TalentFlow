from app.local_ai import (
    analyze_jd_with_ollama,
    get_last_ai_error
)

jd = """
Senior System Level Verification Engineer

Key Responsibilities:
Develop SOC system level test environment for simulation and emulation.
Develop testplan and tests, including error condition tests and stress tests.
Run and debug tests in regressions, both in simulation and on emulator.
Work with other teams in root-causing HW issues.
Create system level test cases.
Validate ROM.
Debug device driver issues and OS boots.

Qualifications:
7 years of DV or validation experience.
5 years of system level verification experience using C.
Understanding of CPU debug architecture and SOC system architecture.
JTAG, UART, SPI, I2C.
Test planning and test case development.
RTL debugging using waveform viewer.
C programming, Make, Python, Perl and shell scripting.
Confluence and Jira.

Preferred:
Validation on emulation, FPGA and post-silicon.
USB, Ethernet, PCIe, DDR.
AI tools in test planning.
SPDM, PLDM, MCTP.
Caliptra and Crypto/security APIs.
Bootloaders and platform firmware.
Firmware authentication and OTP provisioning.
"""

print("Starting direct Ollama analysis...")

result = analyze_jd_with_ollama(jd, timeout=120)

print("\n--- ANALYSIS RESULT ---")

if result:
    print("Provider:", result.get("provider"))
    print("Status:", result.get("analysis_status"))
    print("Skills:", len(result.get("skills", [])))
    print("Mandatory:", result.get("mandatory_skills"))
    print("Desirable:", result.get("desirable_skills"))
else:
    print("Analysis returned None")

print("\n--- ACTUAL ERROR ---")
print(get_last_ai_error() or "No error reported")

