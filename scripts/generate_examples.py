import json
from pathlib import Path
# Manually labeled mock examples, not generated from predictions.
samples=[
("The washer leaks near Red Gate, at 09:00.",{"problem":"washer leaks","landmark":"Red Gate","requested_slot":"09:00"}),
("Fridge is warm; please come at 11:00 near Blue Gate.",{"problem":"fridge is warm","landmark":"Blue Gate","requested_slot":"11:00"}),
("My oven won't heat, near the library, 14:00.",{"problem":"oven won't heat","landmark":"library","requested_slot":"14:00"}),
("AC makes noise. Pink Gate. 16:00 please.",{"problem":"AC makes noise","landmark":"Pink Gate","requested_slot":"16:00"}),
("Actually I will not be home.",{"contradiction":True}),
("फ्रिज ठंडा नहीं, नीला गेट के पास, 11:00 बजे.",{"problem":"फ्रिज ठंडा नहीं","landmark":"नीला गेट","requested_slot":"11:00"}),
("वॉशिंग मशीन में पानी रिस रहा है, लाल गेट, 09:00.",{"problem":"पानी रिस रहा है","landmark":"लाल गेट","requested_slot":"09:00"}),
("मशीन से जलने की गंध आ रही है.",{"problem":"जलने की गंध","urgent":True}),
("शायद दोपहर के बाद आना.",{"ambiguous":True}),
("मुझे फिर फोन मत करना.",{"opt_out":True}),
]
base={"problem":None,"landmark":None,"requested_slot":None,"ambiguous":False,"urgent":False,"contradiction":False,"opt_out":False,"question":None}
Path("data/extraction.jsonl").write_text("".join(json.dumps({"input":x,"output":base|y},ensure_ascii=False)+"\n" for x,y in samples))
