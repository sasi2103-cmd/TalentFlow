import json
import urllib.request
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

body = {
    "model": local_ai.ollama_model(),
    "messages": [
        {"role": "system", "content": local_ai._SYSTEM},
        {
            "role": "user",
            "content": "Extract at most 18 distinct technical skills. Keep evidence short.\nJOB DESCRIPTION:\n" + jd
        }
    ],
    "stream": False,
    "think": False,
    "keep_alive": "10m",
    "format": local_ai._SCHEMA,
    "options": {
        "temperature": 0,
        "num_ctx": 3072,
        "num_predict": 1600
    }
}

request = urllib.request.Request(
    local_ai.ollama_base_url() + "/api/chat",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
    method="POST"
)

with urllib.request.urlopen(request, timeout=120) as response:
    raw = json.loads(response.read().decode("utf-8"))

message = raw.get("message", {})
content = message.get("content", "")

print("Done reason:", raw.get("done_reason"))
print("Output tokens:", raw.get("eval_count"))
print("Response characters:", len(content))
print("Thinking characters:", len(message.get("thinking", "")))
print("Response ending:")
print(repr(content[-600:]))

with open("ollama_raw_response.txt", "w", encoding="utf-8") as f:
    f.write(content)

print("Raw response saved: ollama_raw_response.txt")

