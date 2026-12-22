# Onboarding questions

- **Sector sources.** Which sources list the testing methods, parameters and sample types of pharmaceuticals and of environment? (blocks US-AD33)
- **Regulations.** Are regulations with their limits per parameter also staged, and from which source? (US-AD07, US-AD33)
- **Other modules.** Does Onboarding also stage master data of E-commerce or Inventory, such as chemicals and their CAS numbers, or only Laboratory's?
- **Outbound access.** Production lets web traffic in only through Cloudflare Tunnel. May Odoo's pods reach the hosts of the turned-on sources over HTTPS, and is that limited to a list of hosts in the cluster? (blocks US-AD32, US-AD33)
- **Release.** Is Onboarding published on the Odoo marketplace with the other modules, or installed only on the laboratory's own servers?
- **Organisations listed.** BoA's search lists certification bodies, inspection bodies and other schemes (VICAS, VIAS, VIPAS, VIRAS, GLP) beside laboratories (VILAS, VILAS MED). Does picking an organisation offer only laboratories, and which schemes count as one?
- **Parent sample types.** Which parent sample type do the sample types created from the materials of a list of accredited tests get? Accepting a scope line creates them without a parent. (US-AD41)
- **Keeping the scope current.** Is the laboratory's own organisation collected again on a schedule, and who is told when its scope changes or its certificate nears its end of validity? That needs the laboratory's own organisation recorded once, for example on the company.
- **Vietnamese terms.** What are the Vietnamese terms of Organisation, Sector and Snapshot? The code proposes *Tổ Chức*, *Ngành* and *Bản Lưu Trang*, because *Lĩnh vực* is already the term of a testing field.
- **Demo laboratory's list.** The demo data ships BoA's published list of accredited tests of VILAS 605 as the backup for a live demo, with the laboratory manager's name, telephone and email and BoA's digital signatures removed. Is shipping this real, redacted document in the demo data acceptable, or should the backup be a made-up list?
- **Reviewing a run's staged records.** A collection run stages what it finds for the administrator to review, edit, and accept or reject ([Onboarding](../docs/functional/onboarding_module/features/admin.md#2-reviewing-staged-records-us-ad34-us-ad35)). The person who started the run is notified when it ends, but its records to review wait only in the staged records list, with no task. Should a run that stages records give a review task? Options: (a) a task for the person who started the run, once it ends with records to review, done once none of its records is left to review, each accepted, rejected or superseded; (b) the same task in the administrators' queue; (c) the end notice only. Proposed answer, not decided: (a), because the person who started the run knows what it was for and already gets its end notice, and the task ends on its own once a later run supersedes what is left. (SH-10, US-AD34)

## Related documents

- [Onboarding overview](../docs/functional/onboarding_module/overview.md)
