from app.local_ai import analyze_jd_with_ollama, get_last_ai_error

jd = """
Key Responsibilities Develop SOC system level test environment for simulation and emulation, including log generation, backdoor configuration and device modeling Develop testplan and tests, including error condition tests and stress tests Run and debug tests in regressions, both in simulation and on emulator Work with other teams in root-causing HW issues, and creating system level test cases for them Validation ROM Work with SW team in debugging device driver issues, and OS boots

Qualifications 7 years of DV or validation experience, and 5 years of system Level verification experience using C Has worked through complete project cycle of an SOC ASIC chip Thorough understanding of CPU and its debug architecture, as well as SOC system architecture Proficient in programming and modeling typical SOC connected devices, such as JTAG, UART, SPI, I2C. Proficient in testplanning, test case development using C, and self checking in such tests Proficient in RTL debugging using waveform viewer Mastery in C programming, and fluent in scripting languages such as Make, Python, Perl and shell script Fluent in documentation and issue tracking using Confluence and Jira tools

Preferred experience in Validation on emulation, FPGA and post-silicon Complex IP interface validation of USB, Ethernet, PCIE, DDR Using AI tools in testplanning, generation and debugging

Additional Information Experience with SPDM, PLDM, MCTP protocols Experience with Caliptra, Crypto/security APIs Experience with bootloaders and platform firmware, including initialization, boot flows, reset handling, recovery, and firmware-update mechanisms. Understanding of firmware authentication/signature verification, OTP provisioning

Additional Information Company is committed to attracting, developing, and retaining the highest caliber talent in a diverse and multifaceted environment. We are headquartered in the heart of Silicon Valley, with access to the world's leading research, technology and talent. We are building an exceptional team to secure every node on the internet. For us, solving real-world problems takes precedence over purely theoretical problems. As a result, we prefer individuals with persistence, intelligence and high curiosity over pedigree alone. Working hard and smart, continuous learning and mutual support are all part of who we are. Company is an Equal Opportunity Employer. Company does not discriminate on the basis of race, religion, color, sex, gender identity, sexual orientation, age, non-disqualifying physical or mental disability, national origin, veteran status or any other basis covered by appropriate law. All employment is decided on the basis of qualifications, merit, and business need. About Company Corporation Company is redefining how AI infrastructure gets secured and managed. Founded in 2019, we’re a fast-growing, well-funded team of over 180 people worldwide, building the Trusted Control/Compute Unit (TCU), a new class of semiconductor that integrates hardware security, real-time platform management, and AI-driven optimization. Our TCU-based Platform Efficiency Controller is shipping hardware that makes AI servers measurably more efficient, more secure, and more reliable.
"""

print("Input characters:", len(jd))
result = analyze_jd_with_ollama(jd, timeout=120)

print("Provider:", result.get("provider") if result else None)
print("Status:", result.get("analysis_status") if result else None)
print("Skills:", len(result.get("skills", [])) if result else 0)
print("Actual error:", get_last_ai_error() or "None")
