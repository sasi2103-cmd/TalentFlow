import unittest
import local_ai
class LocalAITests(unittest.TestCase):
 def test_preferred_evidence_is_desirable(self):
  jd="Qualifications: Must have C programming and SoC verification. Preferred: Experience with Jenkins and JIRA. Additional Information: company profile."
  raw={"skills":[
   {"skill_name":"C Programming","category":"Programming","importance":"Mandatory","source_evidence":"Must have C programming"},
   {"skill_name":"Jenkins","category":"Tools","importance":"Mandatory","source_evidence":"Experience with Jenkins"},
   {"skill_name":"JIRA","category":"Tools","importance":"Desirable","source_evidence":"Experience with JIRA"}],
   "soft_skills":[],"education":"","experience_years":5,"domain_knowledge":[],"notes":[]}
  out=local_ai._normalise_result(raw,jd)
  self.assertEqual(out['mandatory_skills'],['C Programming'])
  self.assertEqual(out['desirable_skills'],['Jenkins','JIRA'])
 def test_unverifiable_evidence_is_removed(self):
  jd="Required: C programming and SoC verification."
  raw={"skills":[{"skill_name":"C","category":"Programming","importance":"Mandatory","source_evidence":"Python expertise"}],"soft_skills":[],"education":"","experience_years":0,"domain_knowledge":[],"notes":[]}
  out=local_ai._normalise_result(raw,jd)
  self.assertEqual(out['skills'][0]['source_evidence'],'')
  self.assertTrue(out['notes'])
 def test_separate_protocols_are_preserved(self):
  jd="Required experience with PCIe, USB, Ethernet, DDR, UART and JTAG."
  names=['PCIe','USB','Ethernet','DDR','UART','JTAG']
  raw={"skills":[{"skill_name":n,"category":"Protocol","importance":"Mandatory","source_evidence":f"Required experience with {n}"} for n in names],"soft_skills":[],"education":"","experience_years":0,"domain_knowledge":[],"notes":[]}
  out=local_ai._normalise_result(raw,jd)
  self.assertEqual(out['mandatory_skills'],names)
if __name__=='__main__': unittest.main()
