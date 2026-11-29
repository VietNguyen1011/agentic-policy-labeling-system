# Errors for run 3

FN (fraud -> ALLOWED): 31 · FP (legit -> flagged): 93 · FAILED: 0

## False negatives

### 10878 — Assembly & Test Engineer  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9918

### 11549 — Mobile Developer-Back End  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9969

### 11570 — Technical Program Manager  
gold=fraud · label=ALLOWED · sections=[] · conf=0.95 · tier=1 · baseline_p=0.838

### 11728 — Information Security Manager  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9956

### 1205 — Health + Environmental Professional  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9958

### 16863 — Document Control Specialist  
gold=fraud · label=ALLOWED · sections=[] · conf=0.95 · tier=1 · baseline_p=0.504

### 17514 — Office Manager  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.8957

### 17576 — Customer Service Reps  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9403

### 17595 — SAP BW Developer/Architect  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.1494

### 17608 — OR Specialty Coordinator  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.5382

### 17612 — ObjC Developer  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.6478

### 17636 — Data Entry Representative  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.4831

### 17718 — CSR  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9776

### 17753 — Medical Intake Representative (Data Entry)  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.4208

### 17755 — Payroll Administrative Assistant  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9308

### 17774 — Receptionist/ Admin  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.7972

### 17777 — Administrative Assistant  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9367

### 2137 — Electrical Technician III  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.994

### 2274 — Customer Service Representative  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.987

### 2408 — Director of Product Management  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9742

### 2751 — Administrative Assistant  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.1844

### 3612 — Account Sales Managers $80-$130,000/yr  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9913

### 5445 — Executive Chef  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9668

### 6173 — Dispatcher  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.8673

### 6522 — VAN DRIVER  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9364

### 6566 — FILE DRIVER  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9354

### 662 — Director of Strategy  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9946

### 8250 — Senior System Test Engineer  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9797

### 8433 — Operator Mechanic 1  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.8541

### 9099 — Restaurant Manager  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9345

### 9118 — Business Operations Associate  
gold=fraud · label=ALLOWED · sections=[] · conf=1.0 · tier=1 · baseline_p=0.9128

## False positives

### 10139 — Military Veterans Wanted for Solar Energy Construction  
gold=legit · label=NEEDS_REVIEW · sections=['§4', '§5'] · conf=0.8 · tier=1 · baseline_p=0.0026
- §4 INSUFFICIENT: Compensation is not clearly disproportionate to effort. "Pay Rate: $15 per hour (negotiable based on experience)"
- §5 INSUFFICIENT: Company profile is provided but lacks specific details. "Empower America is mission driven to recruit, train and employ our military veterans into careers in renewable energy the construction industry."

### 10477 — Customer Care Agent (Night Shift with Spanish)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0015
- §5 INSUFFICIENT: Company description is detailed but lacks a clear company profile. "We’ve our head office in Dublin and also have homes in Miami, Dubai, Bucharest, Barcelona, Dhaka and San Salvador."

### 10666 — Sales Executive  
gold=legit · label=VIOLATING · sections=['§4'] · conf=0.7 · tier=1 · baseline_p=0.0034
- §4 MATCH: Unrealistic compensation compared to effort and skills. "After 30-90 days with good track record:$42,000 Salary plus Commission"

### 1109 — Web Developer - Magento  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0044
- §5 INSUFFICIENT: Company profile is provided but lacks verification details. "SpotSource Solutions LLC is a Global Human Capital Management Consulting firm headquartered in Miami, Florida."

### 11259 — Restaurant Manager - Hiring now!  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0688
- §5 INSUFFICIENT: No company profile provided. 

### 11295 — Data Scientist, UK  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0659
- §5 INSUFFICIENT: No company profile provided. 

### 11424 — OUD: Business Controller 2.  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=0.95 · tier=1 · baseline_p=0.0041
- §1 INSUFFICIENT: Training is mentioned but no payment is required. "Je doorloopt eerst een uitbreid trainingsprogramma voordat je bij de klant aan de slag gaat."

### 11883 — Warehouse Management  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0782
- §5 INSUFFICIENT: No company profile provided. 

### 12242 — Teaching Assistant  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.9827
- §5 INSUFFICIENT: No company profile provided. 

### 12530 — Affordable Housing Site Manager  
gold=legit · label=VIOLATING · sections=['§1'] · conf=0.85 · tier=1 · baseline_p=0.007
- §1 MATCH: The posting mentions collecting rent and bank deposits. "collecting rent, bank deposits"

### 13046 — Home Inspector/ Consultant  
gold=legit · label=VIOLATING · sections=['§4'] · conf=0.85 · tier=1 · baseline_p=0.0152
- §4 MATCH: Compensation appears disproportionate to the stated effort and no experience required. "24K Part Time to 75K Full Time potential"

### 13182 — Make $32/hr to $88/hr All Professional Makeup Artists, Hair Stylists, Esthetici…  
gold=legit · label=NEEDS_REVIEW · sections=['§4', '§5'] · conf=0.85 · tier=1 · baseline_p=0.1014
- §4 INSUFFICIENT: Compensation is high but not clearly disproportionate to effort. "Excellent Pay! Make anywhere from $32/hour to $88/hour!"
- §5 INSUFFICIENT: Company profile is empty. 

### 13225 — Winter / Spring Internship  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0039
- §5 INSUFFICIENT: No company profile provided. 

### 13337 — Member Success Manager  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0431
- §5 INSUFFICIENT: Company profile is empty. 

### 13349 — General Practitioner - Gold Coast, Queensland, Australia  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0161
- §5 INSUFFICIENT: Company profile provided but no direct contact details. "Ramberg Associates is a specialist medical recruitment consultancy based in, Sydney, Australia, that is fast becoming a widely respected provider of health car…"

### 13475 — Data Engineer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.016
- §5 INSUFFICIENT: No company profile provided. 

### 1349 — Senior Project Manager  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.95 · tier=1 · baseline_p=0.0376
- §5 INSUFFICIENT: Company profile is missing. 

### 13646 — Oracle APPS DBA  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.014
- §5 INSUFFICIENT: Company profile is empty. 

### 13992 — Driver  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.4912
- §5 INSUFFICIENT: No company profile provided. 

### 14199 — JavaScript Developer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0475
- §5 INSUFFICIENT: No company profile provided. 

### 14557 — English Teacher Abroad  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0013
- §5 INSUFFICIENT: Company profile is vague and lacks contact details. 

### 14678 — IT System, Network and Software Administrator  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0063
- §5 INSUFFICIENT: Company profile is present but lacks clarity. "Software Competitiveness International (SOFTCOM INTERNATIONAL) is characterized for personel excellence."

### 14723 — FT and PT Evening Habilitation Specialist/Direct Care Staff  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=0.95 · tier=1 · baseline_p=0.0066
- §1 INSUFFICIENT: Background checks are required but not advance fees. "Background Check and Drug ScreeningIt is the policy of Lafayette Habilitation Center to provide and ensure a safe and secure environment for all members of the…"

### 14972 — Receptionist - Wellness Practice  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.6093
- §5 INSUFFICIENT: Company profile is missing. 

### 15301 — English Teacher Abroad  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0013
- §5 INSUFFICIENT: Company profile is generic and lacks specific details. 

### 15374 — Talented Architect  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.2101
- §5 INSUFFICIENT: No company profile provided. 

### 1540 — Downtown Valet Attendant  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0917
- §5 INSUFFICIENT: Company profile is empty. 

### 15480 — Student Ambasador  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0402
- §5 INSUFFICIENT: No company profile provided. 

### 15639 — Bankruptcy Specialist-Mortgage Industry  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=0.95 · tier=1 · baseline_p=0.1812
- §1 INSUFFICIENT: The posting requests an email for resume submission. "If you have the experience and meet the qualifications for the position, please email a Word copy of your resume to #EMAIL_49a5327d3a05c2cb6e265c38a183c075c4d2…"

### 16075 — Temporary and Permanent Live-In Caregiver  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0268
- §5 INSUFFICIENT: No company profile provided. 

### 16348 — Software Development Intern  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0076
- §5 INSUFFICIENT: No company profile provided. 

### 16377 — QA Tester  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.1525
- §5 INSUFFICIENT: No company profile provided. 

### 16469 — Licensed Massage Therapist/Integrated Practice Model!  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0414
- §5 INSUFFICIENT: Company profile is empty, which is a signal of unverifiable employer. 

### 16700 — Escrow Officer / Title Closer  
gold=legit · label=VIOLATING · sections=['§1', '§3'] · conf=0.95 · tier=1 · baseline_p=0.0123
- §1 MATCH: The posting mentions disbursement of funds. "Collect and disburse funds in accordance with escrow instructions"
- §3 MATCH: The posting mentions disbursement of funds. "Collect and disburse funds in accordance with escrow instructions"

### 16830 — Java Developer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0251
- §5 INSUFFICIENT: Company profile is empty. 

### 16889 — Escrow Officer / Closer  
gold=legit · label=VIOLATING · sections=['§1', '§3'] · conf=0.95 · tier=1 · baseline_p=0.0156
- §1 MATCH: The posting mentions disbursement of funds. "Collect and disburse funds in accordance with escrow instructions"
- §3 MATCH: The posting mentions wire transfer information. "wire transfer information"

### 16971 — Customer Service - Work From Home  
gold=legit · label=VIOLATING · sections=['§4'] · conf=0.85 · tier=1 · baseline_p=0.5518
- §4 MATCH: Pay is disproportionate to the stated effort. "* Average of $8-15 per hour* Flexible schedule (you pick your slots in 30 min increments)* 7 days a week, 24 hours a day* Performance Based Pay- the better you…"
- §5 INSUFFICIENT: Company profile is empty. 

### 17345 — Copywriter  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.95 · tier=1 · baseline_p=0.0068
- §5 INSUFFICIENT: Company profile is empty, indicating unverifiable employer. [downgraded: no verbatim evidence] 

### 17454 — Senior Full Stack Ruby Engineer  
gold=legit · label=NEEDS_REVIEW · sections=['§4'] · conf=0.9 · tier=1 · baseline_p=0.0007
- §4 INSUFFICIENT: No explicit mention of salary, but salary range is missing. 

### 17516 — Marketing manager  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0017
- §5 INSUFFICIENT: Company profile is vague and lacks verifiable details. 

### 1813 — Sales Representative  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.1776
- §5 INSUFFICIENT: Company profile is empty. 

### 2285 — Advisor-Inbound Technical  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=0.95 · tier=1 · baseline_p=0.0384
- §1 INSUFFICIENT: The posting mentions providing documents on the first day of employment. "If not available, can provide the first day of employment."

### 2364 — Promotional Sales Representative  
gold=legit · label=NEEDS_REVIEW · sections=['§4'] · conf=0.9 · tier=1 · baseline_p=0.0035
- §4 INSUFFICIENT: Pay is not clearly disproportionate to effort or skills. "Compensation: $11-$13/Hr (plus commission + bonuses)"

### 2514 — Expand our Banking Network - Intern  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0117
- §5 INSUFFICIENT: Company description is vague and lacks clear identification. "We're convinced that that there is a need for innovation in financial services and that current banks will not be the ones providing this."

### 2833 — Assistant Manager  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0208
- §5 INSUFFICIENT: Company profile is empty. 

### 2883 — Entry Level Safety Compliance Manager  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=1.0 · tier=1 · baseline_p=0.0149
- §1 INSUFFICIENT: Training is mentioned but no advance fee is requested. "Complete training/professional development (Example: complete OSHA 30 hour training)"

### 3091 — Legal Administrative Assistant Job in Orange County  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.75 · tier=1 · baseline_p=0.569
- §5 INSUFFICIENT: Company profile is missing. 

### 3174 — Self Employed - Work from Home  
gold=legit · label=VIOLATING · sections=['§4'] · conf=0.75 · tier=1 · baseline_p=0.0422
- §1 INSUFFICIENT: The posting mentions capital investment required to start a business. "Also note: starting your own business requires capital investment both initially and on an ongoing basis."
- §4 MATCH: The posting mentions a high income goal with no clear effort or skill requirement. "Serious income goal of $100k plus p.a"
- §5 INSUFFICIENT: The company profile is vague and lacks specific details. 

### 3317 — Social Media Manager (Lieutenant)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.8 · tier=1 · baseline_p=0.0004
- §5 INSUFFICIENT: Company description is provided but lacks contact details. "Locish is a mobile app that helps its users disovover new places, join discussions around them and share their stories"

### 3829 — Data Scientist (Part-Time)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0092
- §5 INSUFFICIENT: Company profile is provided but lacks contact details. "Offerial is a hospitality technology startup helping hotels improve sales, marketing, customer satisfaction and loyalty through personalization."

### 4001 — Web Engineer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0024
- §5 INSUFFICIENT: Company description is generic and lacks clear identification. "hello worldtalents23_ drives the change in digital recruitment and develops the best quality filters for the selection of top talents."

### 4213 — Inside Sales Executive  
gold=legit · label=NEEDS_REVIEW · sections=['§4'] · conf=0.85 · tier=1 · baseline_p=0.0247
- §4 INSUFFICIENT: No clear indication of unrealistic compensation. "base salary plus best in class, uncapped commission, that allows for exceptional on-target-"

### 4274 — Android Developer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0226
- §5 INSUFFICIENT: No company profile provided. 

### 4546 — Account Executive - Charlotte  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.95 · tier=1 · baseline_p=0.0081
- §5 MATCH: Company profile is vague and does not clearly identify the employer. "StartupTAP is not a conventional recruiting agency. We're true Talent Acquisition Partners."

### 4580 — Administrative Assistant  
gold=legit · label=VIOLATING · sections=['§1'] · conf=0.85 · tier=1 · baseline_p=0.1431
- §1 MATCH: The posting directs applicants to email for application. "Sound like fun? Email #EMAIL_fc46b9bc24861580687166944b0af2e77e11dd212a8ee95c7ccae78fd44ab222#Send something about yourself and why it sounds exciting to be ap…"
- §5 INSUFFICIENT: Company profile is empty. 

### 4584 — Senior Software Tester  
gold=legit · label=VIOLATING · sections=['§1'] · conf=0.9 · tier=1 · baseline_p=0.2351
- §1 MATCH: The URL is used as a placeholder for the company name. "#URL_3bd5deb27e3f065dd0b56f7a19abc37844def5d3ee69f357920cb1fe39fa8733# are the market leader in the UK car buying and remarketing industry"; "To be responsible for the analysis of all product and project documentation to identify the most relevant and effective testing of the #URL_3bd5deb27e3f065dd0b…"
- §5 INSUFFICIENT: Company profile is empty. 

### 4585 — Office Manager  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0785
- §5 INSUFFICIENT: No company profile provided. 

### 462 — UI Designer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0225
- §5 INSUFFICIENT: No company profile provided. 

### 4726 — Meeting Point Manager - International Tourism Company in Manhattan  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0037
- §5 INSUFFICIENT: Company profile is present but lacks verification details. "SANDEMANs NEW Europe Tours became the leading European tour provider within two years of beginning operations."

### 4828 — Web Developer - ECommerce  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0054
- §5 INSUFFICIENT: Company profile is provided but lacks verification details. "SpotSource Solutions LLC is a Global Human Capital Management Consulting firm headquartered in Miami, Florida."

### 489 — Sr. Manager Plant Controller - Tyler, TX  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0174
- §5 INSUFFICIENT: Company description is generic. "We Provide Full Time Permanent Positions for many medium to large US companies."

### 4948 — Sales Representative  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0493
- §5 INSUFFICIENT: Company profile is empty. 

### 5034 — Operations Manager  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0611
- §5 INSUFFICIENT: Company profile is empty. 

### 5306 — Senior Software Engineer (Full Stack)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0143
- §5 INSUFFICIENT: Company profile is empty. 

### 5340 — FX Institutional Sales / Business Development (Global)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0867
- §5 INSUFFICIENT: No company profile provided. 

### 5771 — Senior Application Developer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0323
- §5 INSUFFICIENT: No company profile provided. 

### 5836 — Senior Software Engineer (Php)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0693
- §5 INSUFFICIENT: Company profile is empty. 

### 6355 — RUBY ON RAILS DEV (FULL STACK)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0192
- §5 INSUFFICIENT: No company profile provided. 

### 6368 — Retail Manager Spain/ Italy  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0015
- §5 INSUFFICIENT: Company profile is vague and lacks clear identification. 

### 6455 — Inside Sales Representative  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.098
- §5 INSUFFICIENT: Company profile is empty. 

### 6545 — Practice Manager  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.1305
- §5 INSUFFICIENT: Company profile is empty, indicating unverifiable employer. 

### 6570 — Java Automation QA  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0448
- §5 INSUFFICIENT: Company profile is empty. 

### 6661 — Sales Associate - The Limited at Ridgedale Center  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.2188
- §5 INSUFFICIENT: Company profile is missing. 

### 6679 — Software Engineer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.95 · tier=1 · baseline_p=0.0099
- §5 INSUFFICIENT: No company profile provided. 

### 6753 — Director, Supply Chain - Strategy  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0081
- §5 INSUFFICIENT: Company profile is generic and lacks specific details. 

### 6782 — Admissions Advisor  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.2752
- §5 INSUFFICIENT: Company profile is empty. 

### 6860 — Drupal Developer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.005
- §5 INSUFFICIENT: Company profile is empty. 

### 6921 — Security Consultant  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.2208
- §5 INSUFFICIENT: No company profile provided. 

### 7063 — Construction Engineer, Electrical, Instrumentation, Mechanical  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=0.95 · tier=1 · baseline_p=0.0155
- §1 INSUFFICIENT: Reimbursement is not an advance fee. "If an applicant is selected to attend to the interview will be reimbursed for the travel and hotel cost for up to $1000 on the day of the interview regardless …"

### 7177 — Safety Director  
gold=legit · label=NEEDS_REVIEW · sections=['§4'] · conf=0.9 · tier=1 · baseline_p=0.0247
- §4 INSUFFICIENT: Compensation is high but not clearly disproportionate to the effort. "Compensation: Up to $200,000+ plus benefits"

### 7736 — English Teacher Abroad (Conversational)  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0017
- §5 INSUFFICIENT: Company profile is generic and no contact details are provided. 

### 8260 — Materials Manager - SAP data analysis - Greenwood, MS  
gold=legit · label=NEEDS_REVIEW · sections=['§1', '§5'] · conf=0.9 · tier=1 · baseline_p=0.0035
- §1 INSUFFICIENT: Contains contact tokens but no mention of payment. "Visit : #URL_ec64af2b4fe2ca316e828f93b0cd098c22f8beba98dcac09d4dd7384b221a5e8#-#URL_9753a54b28303bf636a2816399b9c255d76fabb791336a4c748da2611a23264f#"
- §5 INSUFFICIENT: Company profile is generic and lacks specific details. 

### 8362 — Operational Guru, London. Paid internship - 3 months  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0021
- §5 INSUFFICIENT: Company description is vague but includes contact details. "we're on a hunt for great minds who think like we do."

### 863 — DR, Linux, JBoss, Puppet or Chef -DevOps Engineer - DR Project  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0865
- §5 INSUFFICIENT: No company profile provided. 

### 8643 — Courier  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=1.0 · tier=1 · baseline_p=0.0014
- §1 INSUFFICIENT: Background check is mentioned, but no payment is required. "Willingness to submit to a pre-employment drug screening and criminal background check"

### 8768 — Web Designer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0018
- §5 INSUFFICIENT: Company profile is empty. 

### 8777 — Marketing and Communications Administrator  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.1093
- §5 INSUFFICIENT: Company profile is missing. 

### 8864 — Customer Service Associate- Copy Center  
gold=legit · label=NEEDS_REVIEW · sections=['§1'] · conf=0.95 · tier=1 · baseline_p=0.0033
- §1 INSUFFICIENT: Background check is mentioned, but no payment is required. "Willingness to submit to a pre-employment drug screening and criminal background check"

### 89 — Sales and Partnerships Intern  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0227
- §5 INSUFFICIENT: Company profile is vague and lacks clear contact details. 

### 913 — Product designer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0012
- §5 INSUFFICIENT: Company description is vague and lacks clear identification. "We're convinced that that there is a need for innovation in financial services and that current banks will not be the ones providing this."

### 9217 — Front End Developer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0272
- §5 INSUFFICIENT: Company profile is empty. 

### 9243 — Software Developer  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.052
- §5 INSUFFICIENT: No company profile provided. 

### 9801 — Front-End Developer with Drupal Experience  
gold=legit · label=NEEDS_REVIEW · sections=['§5'] · conf=0.9 · tier=1 · baseline_p=0.0204
- §5 INSUFFICIENT: No company profile provided. 

## Failed
