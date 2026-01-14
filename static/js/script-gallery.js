document.addEventListener("DOMContentLoaded", function() {
    let lazyImages = document.querySelectorAll('.lazy-load');
    let lazyLoadObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                let img = entry.target;
                img.src = img.dataset.src;
                img.removeAttribute('data-src');  // Удаляем data-src после загрузки
                img.classList.remove("lazy-load");
                lazyLoadObserver.unobserve(img);
            }
        });
    });

    lazyImages.forEach(image => {
        lazyLoadObserver.observe(image);
    });
});





// Функция для добавления класса visible при пересечении с видимой областью


function handleIntersection(entries, observer) {
    entries.forEach(entry => {
        if (entry.isIntersecting) {
            entry.target.classList.add('visible');
            observer.unobserve(entry.target);
        }
    });
}

// Создание и настройка наблюдателя для видимости элементов
const observer = new IntersectionObserver(handleIntersection, {
    threshold: 0.1
});

// Перемешиваем элементы и добавляем их в наблюдатель
document.addEventListener("DOMContentLoaded", () => {
    const elements = Array.from(document.querySelectorAll('.fade-in-viewport'));

    elements.forEach((element) => {
        
        observer.observe(element);
    });

});
// Функция для открытия оверлея с изображением
function openOverlay(imageSrc) {
    const overlay = document.getElementById("overlay");
    const largeImage = document.getElementById("large-image");
    largeImage.src = imageSrc;
    overlay.style.display = "flex";
}

// Функция для закрытия оверлея
function closeOverlay() {
    const overlay = document.getElementById("overlay");
    overlay.style.display = "none";
}

// Функция для смены изображения в оверлее
let currentIndex = 0;
const images = document.querySelectorAll('.clickable-image');

function changeImage(direction) {
    currentIndex += direction;
    if (currentIndex < 0) {
        currentIndex = images.length - 1;
    } else if (currentIndex >= images.length) {
        currentIndex = 0;
    }
    const largeImage = document.getElementById("large-image");
    largeImage.src = images[currentIndex].src;
}

// Добавление обработчиков клика для изображений
images.forEach((image, index) => {
    image.addEventListener('click', () => {
        currentIndex = index;
        openOverlay(image.src);
    });
});


