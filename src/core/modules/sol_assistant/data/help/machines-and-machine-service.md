# How do I maintain machines, their calibration, maintenance and downtime?
Keywords: machine, add machine, calibration, maintenance, repair, downtime, machine service, link method, capacity, machine status, máy, hiệu chuẩn, bảo trì, sửa chữa, ngừng máy, lịch sử bảo trì máy, lịch máy, phương pháp thử
The administrator maintains machines. A machine has a code, name, model, manufacturer, serial number, a location chosen from the locations, and a status: in use, under repair or retired. Only a machine in use runs tests.

Machine use: link the machine to each testing method it can run, with the booking duration on it, covering preparation, measurement and time to repeat a failed measurement, and its capacity in samples, 1 by default. A machine is linked to a method only once; duration is at least one minute and capacity at least one sample.

Service history: record each calibration, maintenance or repair with its date, who did it, its certificate or report number and when the next one is due. A planned service has no date until it is done, and may take the machine out of use for a downtime interval. Edits are kept in the audit trail.

Booking rules:

- New bookings need a currently valid calibration, and a booking cannot end after it. A machine never calibrated, or whose calibration expired, cannot be booked.
- A maintenance interval in days sets the next due date. Planned maintenance reserves unavailable time on the machine schedule; overdue maintenance blocks new bookings until completion is recorded.
- Returning a machine to in use after a repair needs a calibration or maintenance record dated after the repair.
- The calibration, maintenance and recent-repair warning windows are separate settings, 7 days each by default, and never override a booking block.

Adding a machine, changing its status, changing a method link, or recording a calibration, maintenance or downtime recalculates at once the plans of the departments that use it or its methods, and the answers of open orders.

A machine with a proposed, scheduled or running booking cannot be archived.

Source: docs/functional/laboratory_module/features/admin.md, docs/business/testing-schedule.md
