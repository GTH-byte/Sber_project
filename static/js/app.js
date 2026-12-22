const form = document.getElementById("search-form");
const button = document.getElementById("b");
const results = document.getElementById("o");

form.addEventListener("submit", async function (event) {
    event.preventDefault();

    // Получаем введённые пользователем данные
    const profession = document.getElementById("q").value.trim();
    const region = document.getElementById("r").value;

    if (!profession) {
        alert("Введите название профессии");
        return;
    }

    // Показываем состояние загрузки
    button.disabled = true;
    button.textContent = "Анализируем...";
    results.innerHTML = "<p>Собираем вакансии...</p>";

    try {
        // Отправляем запрос Python-серверу
        const response = await fetch("/api", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                q: profession,
                r: region
            })
        });

        if (!response.ok) {
            throw new Error("Ошибка сервера: " + response.status);
        }

        const data = await response.json();

        // Временно показываем полученный ответ
        results.textContent = JSON.stringify(data, null, 2);

    } catch (error) {
        console.error(error);
        results.textContent = "Не удалось получить результаты анализа.";
    } finally {
        button.disabled = false;
        button.textContent = "Проанализировать";
    }
});
