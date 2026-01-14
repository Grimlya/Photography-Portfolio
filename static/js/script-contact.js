document.addEventListener('DOMContentLoaded', () => {
    const headerTitle = document.getElementById('header-title');
    const contactHeader = document.querySelector('#contact .parallax-content h1');
    const contactLabelName = document.querySelector('#contact .contact-form label[for="name"]');
    
    window.addEventListener('scroll', () => {
        const contactHeaderPosition = contactHeader.getBoundingClientRect().top;
        const contactLabelNamePosition = contactLabelName.getBoundingClientRect().top;
        const viewportHeight = window.innerHeight;

        if (contactLabelNamePosition < viewportHeight && contactLabelNamePosition > 0) {
            headerTitle.textContent = 'Contact';
        } else {
            headerTitle.textContent = 'About Me';
        }
    });
});
