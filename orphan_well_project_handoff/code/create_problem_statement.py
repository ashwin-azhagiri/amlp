from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

out='/mnt/data/AI_Assisted_Orphan_Well_Problem_Statement.docx'
doc=Document()
sec=doc.sections[0]
sec.top_margin=Inches(0.7)
sec.bottom_margin=Inches(0.7)
sec.left_margin=Inches(0.8)
sec.right_margin=Inches(0.8)

styles=doc.styles
normal=styles['Normal']
normal.font.name='Times New Roman'
normal._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')
normal.font.size=Pt(10.5)
normal.paragraph_format.space_after=Pt(5)
normal.paragraph_format.line_spacing=1.08

for sname in ['Title','Heading 1','Heading 2']:
    st=styles[sname]
    st.font.name='Times New Roman'
    st._element.rPr.rFonts.set(qn('w:eastAsia'),'Times New Roman')

styles['Title'].font.size=Pt(16)
styles['Title'].font.bold=True
styles['Heading 1'].font.size=Pt(12)
styles['Heading 1'].font.bold=True
styles['Heading 1'].paragraph_format.space_before=Pt(6)
styles['Heading 1'].paragraph_format.space_after=Pt(4)
styles['Heading 2'].font.size=Pt(11)
styles['Heading 2'].font.bold=True
styles['Heading 2'].paragraph_format.space_before=Pt(5)
styles['Heading 2'].paragraph_format.space_after=Pt(3)

p=doc.add_paragraph(style='Title')
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
p.add_run('AI-Assisted Decision Support for Orphaned Oil and Gas Well Risk Assessment in Colorado')

p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.CENTER
r=p.add_run('Problem Statement')
r.bold=True
r.font.size=Pt(11)

paras = [
("Oil and natural gas development has played an important role in the economic and energy history of the United States. However, decades of drilling have also left behind wells that are no longer producing and, in some cases, no longer have a financially responsible operator available to properly maintain or plug them. These wells are commonly referred to as orphaned oil and gas wells. An orphaned well may remain unplugged for years while its surface equipment, casing, cement, and other well components continue to deteriorate. Depending on the condition and location of the well, this deterioration can create environmental, public-safety, and infrastructure concerns."),
("The scale of the problem is significant. The U.S. Geological Survey's 2026 United States Documented Orphaned Well Database contains 130,121 documented unplugged orphaned oil and gas wells across 28 states. The database includes well locations, American Petroleum Institute (API) identifiers, well types, well status information, and other attributes. The actual national problem may be larger because the database represents documented wells and does not necessarily include every undocumented or improperly recorded legacy well."),
("Orphaned wells can create several types of risk. A deteriorated well may release methane or other gases, experience mechanical-integrity problems, contribute to soil or groundwater concerns, or present physical hazards at the surface. The U.S. Department of the Interior identifies methane releases, groundwater contamination, and safety hazards as important concerns associated with orphaned wells. Addressing these wells therefore has implications for environmental protection, public health and safety, climate-related emissions, land restoration, and responsible management of public resources."),
("Recognizing the magnitude of the problem, the federal government has committed substantial resources toward orphaned-well cleanup. The Department of the Interior's State Orphaned Wells Program oversees approximately $4.2 billion in financial resources for eligible states to identify, characterize, plug, remediate, and reclaim orphaned oil and gas wells and associated infrastructure. Although this funding creates opportunities to address legacy wells, financial resources, inspectors, engineers, contractors, and field personnel remain limited relative to the number of wells requiring evaluation. This creates an important decision problem: which wells should receive closer investigation and attention first?"),
("Colorado provides an appropriate case study for addressing this problem. The Colorado Energy and Carbon Management Commission (ECMC) maintains extensive regulatory information concerning oil and gas wells, including well status, inspections, mechanical-integrity testing, corrective actions, environmental observations, spills, and other historical records. Colorado already uses regulatory procedures and prioritization methods to manage orphaned wells. Therefore, the goal of this project is not to replace ECMC's existing process or reproduce a simple rule-based prioritization score. Instead, the project asks whether patterns contained in historical regulatory data can be used by machine-learning models to help identify orphaned wells that are more likely to experience a future documented environmental or well-integrity concern."),
("A preliminary analysis of the datasets collected for this project demonstrates that sufficient information exists to investigate this question. The 2026 USGS dataset contains 1,302 documented orphaned wells in Colorado. When the API identifiers for these wells were normalized and compared with ECMC well-status data, all 1,302 wells were matched successfully. Approximately 1,269 wells, or 97.5 percent, also had historical inspection information available. The available inspection records span multiple years and can be connected with additional ECMC records concerning corrective actions, environmental observations, spills, Bradenhead information, and mechanical-integrity testing."),
("These findings reveal both an opportunity and a challenge. Government agencies already possess large amounts of historical information, but those records exist across multiple datasets and were primarily collected for regulatory and operational purposes rather than machine-learning analysis. A regulator or engineer may need to examine numerous historical records to understand the condition of an individual well. When hundreds or thousands of wells must be evaluated, identifying meaningful patterns manually becomes increasingly difficult."),
("Machine learning provides a potential method for analyzing these historical patterns systematically. Rather than assigning risk solely according to predetermined rules, a model can be trained on historical well characteristics and past inspection information and then evaluated on whether those characteristics are associated with later documented concerns. The purpose of such a model would be to provide decision support, not to make final regulatory or engineering decisions."),
]

for t in paras:
    p=doc.add_paragraph(t)
    p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY

h=doc.add_paragraph(style='Heading 1')
h.add_run('Research Question')
p=doc.add_paragraph()
p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
r=p.add_run('Can machine-learning models use historical well characteristics and inspection history to identify Colorado orphaned oil and gas wells that are more likely to have a documented environmental or well-integrity concern during a future inspection period?')
r.bold=True

more = [
("To answer this question appropriately, the project must distinguish between information that would have been known at the time a prediction was made and events that occurred afterward. For example, a historical cutoff date such as January 1, 2023 can be established. Well characteristics and inspection information recorded before that date can be used as model inputs, while environmental, integrity, spill, or corrective-action events occurring after the cutoff can be used to construct the prediction outcome. This time-based design is important because it prevents the model from using information about an event to predict that same event."),
("Potential predictive variables include well type, well status, geographic location, length of time in a particular status, number of previous inspections, previous corrective actions, prior spill observations, previous environmental findings, Bradenhead history, and mechanical-integrity testing information when available. These variables can be transformed into one record per orphaned well and used to train classification models such as logistic regression, decision trees, random forests, support vector machines, and gradient-boosting models."),
("The prediction target must also be defined objectively. A positive outcome should represent a documented concern supported by the historical regulatory records rather than an arbitrary definition of \"high risk.\" Examples may include qualifying environmental findings, spill or release observations, documented well-integrity concerns, or corrective actions associated with leakage or environmental conditions. The exact definition will be finalized after examining the underlying descriptions and outcome fields to ensure that a record indicates an actual concern rather than merely that an inspection occurred."),
("Model performance should not be evaluated using accuracy alone. Because the wells experiencing documented concerns are expected to represent a smaller portion of the overall dataset, metrics such as precision, recall, F1 score, ROC-AUC, and precision-recall AUC are more appropriate. Recall may be particularly important because a false negative would occur when a well with a future documented concern is classified as unlikely to experience one. In a decision-support setting, overlooking such a well may be more consequential than recommending additional review of a well that ultimately does not experience a serious problem."),
("The final system is envisioned as a functional web-based application that allows users to view orphaned wells geographically, examine historical information, and view model-generated estimates of future concern. The application could categorize wells into relative levels of predicted concern and explain which historical factors contributed most strongly to each prediction. Explainability is critical because regulators, engineers, environmental professionals, and other decision makers should be able to understand why a model produced a particular result rather than receiving an unexplained numerical score."),
("This project also recognizes important ethical and technical limitations. A statistical association does not prove that an orphaned well caused a particular environmental condition. In addition, public regulatory records may contain missing values, inconsistent reporting, or differences in inspection frequency. Wells that are inspected more frequently may appear to experience more problems simply because more information has been collected about them. These limitations must be considered when interpreting model results."),
("For these reasons, the proposed AI system will not determine whether a well should automatically be plugged, classify a well as environmentally dangerous, or replace professional engineering judgment. Instead, its purpose is to determine whether historical data and machine learning can provide an additional evidence-based tool for identifying wells that may warrant closer investigation."),
("If successful, the project could demonstrate how existing public regulatory data can be transformed into predictive information that supports more efficient inspection and remediation planning. With thousands of orphaned wells documented nationally and billions of dollars being invested in plugging and reclamation, improving how limited resources are directed toward potential environmental and infrastructure concerns represents a meaningful societal application of artificial intelligence. The project therefore combines machine learning, environmental protection, public-resource management, and responsible AI within a practical real-world problem."),
]
for t in more:
    p=doc.add_paragraph(t)
    p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY

h=doc.add_paragraph(style='Heading 1')
h.add_run('References')
refs=[
"U.S. Geological Survey. (2026). United States Documented Orphaned Well Database 2026. https://doi.org/10.5066/P13FHBYG",
"U.S. Department of the Interior. State Orphaned Wells Program. https://www.doi.gov/orphanedwells/state-orphaned-wells-program",
"Colorado Energy and Carbon Management Commission. Data, maps, and regulatory records. https://ecmc.colorado.gov/"
]
for ref in refs:
    p=doc.add_paragraph(ref)
    p.paragraph_format.left_indent=Inches(0.25)
    p.paragraph_format.first_line_indent=Inches(-0.25)
    p.paragraph_format.space_after=Pt(2)

# footer page number
for section in doc.sections:
    footer=section.footer
    p=footer.paragraphs[0]
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    run=p.add_run()
    fldChar1=OxmlElement('w:fldChar'); fldChar1.set(qn('w:fldCharType'),'begin')
    instrText=OxmlElement('w:instrText'); instrText.set(qn('xml:space'),'preserve'); instrText.text=' PAGE '
    fldChar2=OxmlElement('w:fldChar'); fldChar2.set(qn('w:fldCharType'),'end')
    run._r.append(fldChar1); run._r.append(instrText); run._r.append(fldChar2)

# metadata
doc.core_properties.title='AI-Assisted Decision Support for Orphaned Oil and Gas Well Risk Assessment in Colorado'
doc.core_properties.subject='Class Project Problem Statement'

doc.save(out)
print(out)
