import google.generativeai as genai

genai.configure(api_key="AIzaSyDeJr-oS8Rg41anQozxCFopi7F-EMq949M")

model = genai.GenerativeModel("gemini-2.0-flash")


response = model.generate_content("Hello, are you working?")
print(response.text)
