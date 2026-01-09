import gradio as gr
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch

MODEL_NAME = "Kaushalraj27/hospital-department-classifier"

tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME)

labels = [
    "Cardiology",
    "Dermatology",
    "ENT",
    "Endocrinology",
    "Gastroenterology",
    "General Medicine",
    "Neurology",
    "Orthopedics",
    "Psychiatry",
    "Pulmonology"
]

def predict_department(text):
    inputs = tokenizer(text, return_tensors="pt", truncation=True, padding=True)
    with torch.no_grad():
        outputs = model(**inputs)
    pred = torch.argmax(outputs.logits, dim=1).item()
    return labels[pred]

demo = gr.Interface(
    fn=predict_department,
    inputs=gr.Textbox(lines=3, placeholder="Enter patient symptoms..."),
    outputs=gr.Textbox(label="Predicted Department"),
    title="🏥 Hospital Agentic AI – Department Prediction",
    description="Enter symptoms to predict the hospital department"
)

demo.launch()
