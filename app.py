from flask import Flask, render_template,send_from_directory,request
import os
from PIL import Image



app = Flask(__name__)

def remove_metadata_and_compress(input_dir, quality=85, sizes=[100, 300, 500, 750, 1000, 1500, 2500]):
    output_dir = input_dir  # Обрабатываем изображения на месте

    for filename in os.listdir(input_dir):
        if filename.lower().endswith(('png', 'jpg', 'jpeg')):
            # Пропускаем файлы, которые уже являются версиями с разными разрешениями
            if any(suffix in filename for suffix in ['_100w', '_300w', '_500w', '_750w', '_1000w', '_1500w', '_2500w']):
                continue
            
            input_path = os.path.join(input_dir, filename)
            
            # Открываем изображение
            image = Image.open(input_path)
            
            # Конвертируем в режим RGB, если изображение в режиме RGBA
            if image.mode == 'RGBA':
                image = image.convert('RGB')

            for size in sizes:
                output_path = os.path.join(output_dir, f"{os.path.splitext(filename)[0]}_{size}w.jpg")
                if os.path.exists(output_path):
                    continue  # Пропустить обработку, если файл уже существует
                
                width, height = image.size
                aspect_ratio = height / width
                new_width = size
                new_height = int(size * aspect_ratio)
                
                resized_image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
                
                # Сохраняем изображение с заданным качеством и без метаданных
                resized_image.save(output_path, 'JPEG', quality=quality)
                print(f"Processed {filename} to {size}w")
                
def get_image_data(image_folder):
    images = []
    for filename in os.listdir(image_folder):
        if filename.endswith(('jpg', 'jpeg', 'png', 'gif')) and not any(suffix in filename for suffix in ['_100w', '_300w', '_500w', '_750w', '_1000w', '_1500w', '_2500w']):
            # Получаем размеры изображения
            image_path = os.path.join(image_folder, filename)
            with Image.open(image_path) as img:
                width, height = img.size
                images.append({
                    'filename': filename,
                    'width': width,
                    'height': height
                })
    return images                
                
@app.route('/')
def home():
    return render_template('main.html')

@app.route('/Portfolio')
def menuportfolio():
   return render_template('portfolio.html')

@app.route('/automotive')
def automotive_portfolio():
    image_folder = 'static/images/automotive/photo'
    images = get_image_data(image_folder)
    return render_template('automotive.html', images=images)

@app.route('/events')
def events_portfolio():
    image_folder = 'static/images/events/photo'
    images = get_image_data(image_folder)
    return render_template('events.html', images=images)

@app.route('/realstate')
def realstate_portfolio():
    image_folder = 'static/images/realstate/photo'
    images = get_image_data(image_folder)
    return render_template('realstate.html', images=images)
    
    
@app.route('/contacts')
def contact_form():
    return render_template('contact.html')

@app.route('/sitemap.xml')
def sitemap():
    return send_from_directory('.', 'sitemap.xml')

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # Получение данных из формы
        name = request.form.get('name')
        email = request.form.get('email')
        message = request.form.get('message')

        # Обработка данных, например, сохранение в базу данных или отправка email
        print(f"Name: {name}, Email: {email}, Message: {message}")
        return render_template('contact.html')

if __name__ == '__main__':
   image_folder1 = 'static/images/realstate/photo'
   image_folder2 = 'static/images/automotive/photo'
   image_folder3 = 'static/images/events/photo'
   remove_metadata_and_compress(image_folder1) 
   remove_metadata_and_compress(image_folder2)
   remove_metadata_and_compress(image_folder3)
   app.run(debug=True)

