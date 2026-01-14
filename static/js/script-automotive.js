let currentIndex = 0; // Индекс текущего изображения
const images = []; // Массив для хранения источников изображений
const overlay = document.getElementById('overlay'); // Получаем оверлей
const largeImage = document.getElementById('large-image'); // Получаем элемент большого изображения

document.addEventListener("DOMContentLoaded", function() {
    const items = document.querySelectorAll('.fade-in-viewport');
    const imageElements = document.querySelectorAll('.clickable-image');

    const observerOptions = {
        root: null, // Использовать viewport
        rootMargin: '0px',
        threshold: 0.1 // Элемент должен быть на 10% видим
    };

    const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (entry.isIntersecting) {
                const img = entry.target.querySelector('img'); // Получаем элемент img внутри figure

                // Устанавливаем src для изображения только когда элемент видим
                if (img && img.getAttribute('data-src')) {
                    img.src = img.getAttribute('data-src'); // Загружаем изображение
                    entry.target.classList.add('visible'); // Добавляем класс для видимости
                }

                observer.unobserve(entry.target); // Останавливаем наблюдение за этим элементом
            }
        });
    }, observerOptions);

    items.forEach(item => {
        observer.observe(item); // Наблюдаем за каждым элементом
    });

    imageElements.forEach((image, index) => {
        images.push(image.getAttribute('data-src')); // Заполняем массив источников изображений
        image.addEventListener('click', function() {
            currentIndex = index; // Устанавливаем текущий индекс
            showImage(currentIndex); // Показываем увеличенное изображение
        });
    });

    // Обработчик для кнопки закрытия оверлея
    const closeButton = document.getElementById('close-button');
    closeButton.addEventListener('click', closeOverlay);

    // Обработчики для стрелок
    document.getElementById('prev-button').addEventListener('click', function() {
        changeImage(-1); // Смена на предыдущее изображение
    });

    document.getElementById('next-button').addEventListener('click', function() {
        changeImage(1); // Смена на следующее изображение
    });
});

// Функция для отображения изображения в оверлее
function showImage(index) {
    largeImage.src = images[index]; // Устанавливаем изображение
    overlay.style.display = 'flex'; // Показываем оверлей
}

// Функция для смены изображений
function changeImage(direction) {
    currentIndex += direction; // Увеличиваем или уменьшаем индекс

    // Проверяем границы массива
    if (currentIndex < 0) {
        currentIndex = images.length - 1; // Переход на последнее изображение
    } else if (currentIndex >= images.length) {
        currentIndex = 0; // Переход на первое изображение
    }

    showImage(currentIndex); // Показываем новое изображение
}

// Функция для скрытия оверлея
function closeOverlay() {
    overlay.style.display = 'none'; // Скрываем оверлей
}
