// Слайдшоу: первый слайд уже виден и грузится сразу, остальные — после загрузки страницы.
let slideIndex = 0;
const slides = document.getElementsByClassName("mySlides");

function loadSlide(slide) {
    slide.querySelectorAll('[data-srcset]').forEach((el) => {
        el.srcset = el.dataset.srcset;
        el.removeAttribute('data-srcset');
    });
    slide.querySelectorAll('img[data-src]').forEach((img) => {
        img.src = img.dataset.src;
        img.removeAttribute('data-src');
    });
}

function showSlides() {
    if (!slides.length) return;
    for (let i = 0; i < slides.length; i++) slides[i].style.opacity = "0";
    slideIndex = slideIndex % slides.length;
    slides[slideIndex].style.opacity = "1";
    loadSlide(slides[(slideIndex + 1) % slides.length]);   // следующий слайд — заранее
    slideIndex++;
}

if (slides.length) {
    slideIndex = 1;                                    // первый слайд уже показан сервером
    window.addEventListener('load', () => loadSlide(slides[1 % slides.length]));
    setInterval(showSlides, 5500);
}

document.addEventListener('DOMContentLoaded', (event) => {
    // Выпадающее меню для портфолио
    const portfolioLink = document.querySelector('.portfolio-link');
    const dropdownContent = document.querySelector('.header-nav-folder-content');

    portfolioLink.addEventListener('mouseover', () => {
        dropdownContent.classList.add('show');
    });

    portfolioLink.addEventListener('mouseout', () => {
        setTimeout(() => {
            if (!dropdownContent.matches(':hover')) {
                dropdownContent.classList.remove('show');
            }
        }, 300);
    });

    dropdownContent.addEventListener('mouseleave', () => {
        dropdownContent.classList.remove('show');
    });

    // Гамбургер-меню и крестик
    const hamburgerIcon = document.querySelector('.hamburger-menu');
    const mobileMenu = document.querySelector('.mobile-menu');
    const hamburgerLines = document.querySelector('.hamburger-icon');  // Иконка гамбургера
    const closeIcon = document.querySelector('.close-icon');  // Иконка крестика
    
    // Скрыть иконку крестика при загрузке
    closeIcon.style.display = 'none';

    hamburgerIcon.addEventListener('click', () => {
        mobileMenu.classList.toggle('show');

        if (mobileMenu.classList.contains('show')) {
            // Показать крестик, скрыть гамбургер
            hamburgerLines.style.display = 'none';
            closeIcon.style.display = 'block';
        } else {
            // Показать гамбургер, скрыть крестик
            hamburgerLines.style.display = 'flex';
            closeIcon.style.display = 'none';
        }
    });
    
    // Закрытие меню при клике на любую ссылку
    mobileMenu.querySelectorAll('a').forEach(link => {
        link.addEventListener('click', () => {
            mobileMenu.classList.remove('show');
            // Показать гамбургер, скрыть крестик
            hamburgerLines.style.display = 'flex';
            closeIcon.style.display = 'none';
        });
    });
});




