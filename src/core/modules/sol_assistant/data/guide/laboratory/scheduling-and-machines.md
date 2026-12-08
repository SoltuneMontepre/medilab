# Scheduling and machines

- **Machine** (máy): in use, under repair or retired; it needs valid calibration to be booked.
- **Location** (vị trí): a floor, room, bench or sampling point; a bookable one is reserved for the steps that name it.
- **Machine booking** (lịch đặt máy): one sample test booked for one authorized tester and one interval, on a machine only when its way needs one, with the locations its steps name. Statuses: proposed, scheduled, in progress, done; or cancelled. Bookings of the same method may share one machine interval, called a run (lần chạy máy).
- **Scheduling plan** (kế hoạch lịch thử nghiệm): a department's proposed bookings for its received, not-started sample tests. A proposed booking reserves nothing until the head of department approves it.
- **Plan revision** (phương án xếp lại lịch): a recalculation that moves scheduled bookings, such as when urgent work needs their slots. Proposed, approved by the head of each affected department, then applied. A move that would miss an expected return date is held back until the customer agrees; a push-back of a machine's day is a plan revision too.
- **Reschedule request** (yêu cầu dời lịch): a tester's request, with a reason, to move their scheduled booking; the Lab Head approves or refuses it.

## Flow

The department's plan places each received, not-started test in a proposed booking, in the order of its priority class, then expected return date, then arrival. Once approved, a booking reserves its tester, machine and locations, and the tester is reminded before it starts.

## Words people use

- **Proposed** (đề xuất): a booking or slot the plan suggests; it reserves nothing until approved.
- **Pinned**: a booking the head placed or moved by hand, or one moved by an approved reschedule request; plan revisions do not move it.
- **Missed**: a scheduled booking whose start passed without the tester starting it.
- **Overrun**, past its end: a measurement still running after its booking's end.
- **Preempt** (nhường lịch): the Lab Head cancelling a not-started booking so higher-priority work takes its slot.
- **Push back**: moving the rest of a machine's day later to fit urgent work in, allowed by each affected head.
