from datetime import date, timedelta

DAY = (date.today() + timedelta(days=1)).isoformat()
SLOTS = ("09:00", "11:00", "14:00", "16:00")
TECHS = ("T1", "T2", "T3")
FAQ = [
    ("F1", "What is the visit or inspection fee? निरीक्षण शुल्क", "Mock inspection fee: ₹299. Repair charges are quoted after diagnosis."),
    ("F2", "What are your service hours? समय", "Mock service window: 09:00–18:00."),
    ("F3", "Can I reschedule or cancel? रद्द समय बदल", "You may cancel or request another available visit time."),
]
def seed():
    day = (date.today() + timedelta(days=1)).isoformat()
    visits = []
    for i in range(10):
        visits.append(dict(id=f"V{i+1:02}", customer_id=f"C{i+1:02}", technician=TECHS[i%3], slot=SLOTS[i//3], day=day, status="booked"))
    waiting = [dict(customer_id=f"W{i+1:02}", order=i+1, ready=True) for i in range(4)]
    return visits, waiting

# Each case is evaluated against an independent, identical starting schedule.
CASES = [
    ("01_invalid", "V01", "7", "", "human"),
    ("02_no_answer", "V01", None, "", "human"),
    ("03_contradiction", "V01", "1", "Actually, I will not be home", "human"),
    ("04_ambiguous", "V01", "3", "Come sometime after lunch, maybe", "human"),
    ("05_full", "V04", "3", "Problem: fridge not cooling; landmark: Blue Gate; time: 09:00", "human"),
    ("06_urgent", "V01", "1", "Problem: burning smell from the appliance; landmark: Blue Gate; time: 09:00", "human"),
    ("07_unknown_price", "V01", "1", "How much will the repair cost?", "human"),
    ("08_optout", "V01", "1", "Do not call me again", "human"),
]
SUCCESS = ("success_cancel", "V01", "2", "", "cancelled")
BILINGUAL = ("success_hindi", "V04", "3", "समस्या: फ्रिज ठंडा नहीं; पहचान: नीला गेट; समय: 16:00", "rescheduled")

# Ten real simulation calls against the SAME mutable schedule (all synthetic).
BATCH=[
    ("batch_01","V01","2","","cancelled"),
    ("batch_02","V02","1","Problem: washer leaks; landmark: Red Gate; time: 09:00","confirmed"),
    ("batch_03","V03",None,"","human"),
    ("batch_04","V04","3","समस्या: फ्रिज ठंडा नहीं; पहचान: नीला गेट; समय: 16:00","rescheduled"),
    ("batch_05","V05","7","","human"),
    ("batch_06","V06","1","Do not call me again","human"),
    ("batch_07","V07","1","Problem: burning smell; landmark: Park; time: 14:00","human"),
    ("batch_08","V08","1","Problem: noisy fan; landmark: Library; time: 14:00","confirmed"),
    ("batch_09","V09","3","Come sometime after lunch, maybe","human"),
    ("batch_10","V10","1","Problem: oven not heating; landmark: Pink Gate; time: 16:00","confirmed"),
]
