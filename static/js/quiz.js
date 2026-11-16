(function () {
    const form = document.getElementById('quiz-form');
    const timerEl = document.getElementById('timer');
    const bar = document.getElementById('progress-bar');
    const label = document.getElementById('progress-label');
    const total = parseInt(form.dataset.total, 10);

    // таймер только показывает время; решение о сроке принимает сервер
    const endAt = Date.now() + parseInt(timerEl.dataset.seconds, 10) * 1000;
    let submitted = false;

    function tick() {
        const left = Math.max(0, Math.round((endAt - Date.now()) / 1000));
        const minutes = String(Math.floor(left / 60)).padStart(2, '0');
        const seconds = String(left % 60).padStart(2, '0');
        timerEl.textContent = minutes + ':' + seconds;
        timerEl.classList.toggle('timer--warn', left <= 60);

        if (left === 0 && !submitted) {
            submitted = true;
            form.submit(); // автоматическое завершение по истечении времени
        }
    }

    function updateProgress() {
        const answered = new Set();
        form.querySelectorAll('input[type="radio"]:checked').forEach(function (input) {
            answered.add(input.name);
        });
        const percent = total ? (answered.size / total) * 100 : 0;
        bar.style.width = percent + '%';
        label.textContent = 'Отвечено ' + answered.size + ' из ' + total;
    }

    form.addEventListener('change', updateProgress);
    form.addEventListener('submit', function () {
        submitted = true;
        form.querySelector('button[type="submit"]').disabled = true; // защита от двойной отправки
    });

    window.quizTimer = setInterval(tick, 500);
    tick();
    updateProgress();
})();