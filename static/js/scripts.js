document.addEventListener('DOMContentLoaded', function() {
    // Элементы формы
    const bookSearchInput = document.getElementById('bookSearch');
    const bookSuggestions = document.getElementById('book-suggestions');
    const bookIdField = document.getElementById('book_id');
    const qtyField = document.getElementById('quantity');
    const qtyPlus = document.getElementById('qtyPlus');
    const qtyMinus = document.getElementById('qtyMinus');
    const qtyHint = document.getElementById('qtyHint');
    
    // Переменные для сканера
    let studentStream = null;
    let studentScanningInterval = null;
    let studentScannedCodes = new Set();
    let availableCopies = [];
    let debounceTimer;
    let selectedBookId = null;

    // === ПОИСК КНИГ ===
    if (bookSearchInput) {
        let debounceTimer;

        // Функция для загрузки и рендера подсказок
        function loadBookSuggestions(query = '') {
            const groupId = document.getElementById('current_group_id').value || 
                            document.getElementById('group_id_hidden')?.value;

            if (!groupId) {
                bookSuggestions.innerHTML = '<div class="book-item text-muted">Сначала выберите группу</div>';
                bookSuggestions.style.display = 'block';
                return;
            }

            fetch(`/search-books?q=${encodeURIComponent(query)}&group_id=${groupId}`)
                .then(r => r.json())
                .then(books => {
                    bookSuggestions.innerHTML = '';
                    
                    if (books.length === 0) {
                        bookSuggestions.innerHTML = '<div class="book-item text-muted">Книги не найдены</div>';
                    } else {
                        bookSuggestions.innerHTML = '<div class="suggestions-header">' + 
                            (query ? `Результаты для "${query}":` : 'Доступные книги:') + 
                            '</div>';
                        
                        books.forEach(book => {
                            const item = document.createElement('div');
                            item.className = 'book-item';
                            item.innerHTML = `
                                <div class="book-name">${book.name}</div>
                                <div class="book-details">
                                    ${book.publisher} | Доступно: ${book.available} шт.
                                </div>
                            `;
                            item.onclick = () => selectBook(book);
                            bookSuggestions.appendChild(item);
                        });
                    }
                    
                    bookSuggestions.style.display = 'block';
                })
                .catch(err => {
                    console.error('Ошибка поиска книг:', err);
                    bookSuggestions.innerHTML = '<div class="book-item text-muted">Ошибка загрузки</div>';
                    bookSuggestions.style.display = 'block';
                });
        }

        // При вводе текста — с debounce
        bookSearchInput.addEventListener('input', function() {
            clearTimeout(debounceTimer);
            const query = this.value.trim();
            
            debounceTimer = setTimeout(() => {
                loadBookSuggestions(query);
            }, 300);
        });

        // При фокусе/клике — показываем все книги (или по пустому запросу)
        bookSearchInput.addEventListener('focus', function() {
            loadBookSuggestions(this.value.trim());
        });

        // Скрываем подсказки при клике вне поля
        document.addEventListener('click', function(e) {
            if (!bookSearchInput.contains(e.target) && !bookSuggestions.contains(e.target)) {
                bookSuggestions.style.display = 'none';
            }
        });
    }

    function selectBook(book) {
        bookSearchInput.value = book.name;
        bookIdField.value = book.id;
        selectedBookId = book.id;
        bookSuggestions.style.display = 'none';
        
        // Очищаем предыдущие данные
        studentScannedCodes.clear();
        qtyField.value = 0;
        document.getElementById('mainAttachedBlock').style.display = 'none';
        
        // Загружаем доступные экземпляры
        fetch(`/get-available-copies/${book.id}`)
            .then(r => r.json())
            .then(copies => {
                availableCopies = copies;
                qtyPlus.disabled = false;
                qtyMinus.disabled = false;
                qtyHint.textContent = `Доступно: ${copies.length}. Выберите количество или отсканируйте коды`;
            })
            .catch(err => {
                console.error('Ошибка загрузки экземпляров:', err);
                qtyHint.textContent = 'Ошибка загрузки экземпляров';
            });
    }

    // === УПРАВЛЕНИЕ КОЛИЧЕСТВОМ ===
    if (qtyPlus) {
        qtyPlus.addEventListener('click', function() {
            let current = parseInt(qtyField.value) || 0;
            if (current < availableCopies.length) {
                qtyField.value = current + 1;
                updateAttachedFromQuantity();
            }
        });
    }

    if (qtyMinus) {
        qtyMinus.addEventListener('click', function() {
            let current = parseInt(qtyField.value) || 0;
            if (current > 0) {
                qtyField.value = current - 1;
                updateAttachedFromQuantity();
            }
        });
    }

    // Функция для автоматического привязывания экземпляров при изменении количества
    function updateAttachedFromQuantity() {
        const quantity = parseInt(qtyField.value) || 0;
        
        if (quantity === 0) {
            studentScannedCodes.clear();
            document.getElementById('mainAttachedBlock').style.display = 'none';
            return;
        }

        // Берем первые N доступных экземпляров
        studentScannedCodes.clear();
        for (let i = 0; i < quantity && i < availableCopies.length; i++) {
            studentScannedCodes.add(availableCopies[i]);
        }

        // Обновляем отображение
        if (studentScannedCodes.size > 0) {
            document.getElementById('mainAttachedBlock').style.display = 'block';
            document.getElementById('mainAttachedCount').textContent = `Прикреплено экземпляров: ${studentScannedCodes.size}`;
            
            const mainList = document.getElementById('mainAttachedList');
            mainList.innerHTML = '';
            studentScannedCodes.forEach(code => {
                const item = document.createElement('div');
                item.className = 'attached-item';
                item.innerHTML = `
                    <span>${code}</span>
                    <button onclick="removeStudentCode('${code}')">×</button>
                `;
                mainList.appendChild(item);
            });
        }
    }

    // === СКАНЕР QR-КОДОВ ===
    window.openStudentScanner = function() {
        if (!selectedBookId) {
            showError('Сначала выберите книгу');
            return;
        }

        const modal = new bootstrap.Modal(document.getElementById('qrStudentScannerModal'));
        modal.show();
        startStudentScanner();
    };

    function startStudentScanner() {
        const video = document.getElementById('qr-student-video');
        const manualInput = document.getElementById('manualStudentCodes');

        // Обработка ручного ввода
        manualInput.addEventListener('input', function() {
            const lines = this.value.split('\n').map(l => l.trim()).filter(l => l);
            studentScannedCodes.clear();
            lines.forEach(code => studentScannedCodes.add(code));
            updateStudentAttached();
        });

        navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
            .then(stream => {
                studentStream = stream;
                video.srcObject = stream;
                video.play();
                studentScanningInterval = setInterval(() => scanStudentFrame(video), 300);
            })
            .catch(err => {
                console.error('Ошибка доступа к камере:', err);
                alert('Не удалось получить доступ к камере. Используйте ручной ввод.');
            });
    }

    function scanStudentFrame(video) {
        const canvas = document.createElement('canvas');
        const context = canvas.getContext('2d');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        context.drawImage(video, 0, 0, canvas.width, canvas.height);
        const imageData = context.getImageData(0, 0, canvas.width, canvas.height);
        const code = jsQR(imageData.data, imageData.width, imageData.height);
        
        if (code && code.data) {
            const scannedCode = code.data.trim();
            if (!studentScannedCodes.has(scannedCode)) {
                studentScannedCodes.add(scannedCode);
                updateStudentAttached();
                // Обновляем поле ручного ввода
                const manualInput = document.getElementById('manualStudentCodes');
                manualInput.value = Array.from(studentScannedCodes).join('\n');
            }
        }
    }

    window.stopStudentScanner = function() {
        if (studentStream) {
            studentStream.getTracks().forEach(track => track.stop());
            studentStream = null;
        }
        if (studentScanningInterval) {
            clearInterval(studentScanningInterval);
            studentScanningInterval = null;
        }
    };

    window.closeStudentScanner = function() {
        stopStudentScanner();
        const modal = bootstrap.Modal.getInstance(document.getElementById('qrStudentScannerModal'));
        modal.hide();
        
        // Обновляем основной блок
        if (studentScannedCodes.size > 0) {
            // Синхронизируем количество с отсканированными кодами
            qtyField.value = studentScannedCodes.size;
            
            document.getElementById('mainAttachedBlock').style.display = 'block';
            document.getElementById('mainAttachedCount').textContent = `Прикреплено экземпляров: ${studentScannedCodes.size}`;
            
            const mainList = document.getElementById('mainAttachedList');
            mainList.innerHTML = '';
            studentScannedCodes.forEach(code => {
                const item = document.createElement('div');
                item.className = 'attached-item';
                item.innerHTML = `
                    <span>${code}</span>
                    <button onclick="removeStudentCode('${code}')">×</button>
                `;
                mainList.appendChild(item);
            });
        }
    };

    function updateStudentAttached() {
        const count = studentScannedCodes.size;
        document.getElementById('studentAttachedCount').textContent = `Прикреплено экземпляров: ${count}`;
        
        const list = document.getElementById('studentAttachedList');
        list.innerHTML = '';
        
        studentScannedCodes.forEach(code => {
            const item = document.createElement('div');
            item.className = 'attached-item';
            item.innerHTML = `
                <span>${code}</span>
                <button onclick="removeStudentCodeFromModal('${code}')">×</button>
            `;
            list.appendChild(item);
        });
    }

    window.removeStudentCodeFromModal = function(code) {
        studentScannedCodes.delete(code);
        updateStudentAttached();
        // Обновляем поле ручного ввода
        const manualInput = document.getElementById('manualStudentCodes');
        manualInput.value = Array.from(studentScannedCodes).join('\n');
    };

    window.removeStudentCode = function(code) {
        studentScannedCodes.delete(code);
        
        // Синхронизируем количество
        qtyField.value = studentScannedCodes.size;
        
        // Обновляем основной блок
        if (studentScannedCodes.size > 0) {
            document.getElementById('mainAttachedCount').textContent = `Прикреплено экземпляров: ${studentScannedCodes.size}`;
            
            const mainList = document.getElementById('mainAttachedList');
            mainList.innerHTML = '';
            studentScannedCodes.forEach(c => {
                const item = document.createElement('div');
                item.className = 'attached-item';
                item.innerHTML = `
                    <span>${c}</span>
                    <button onclick="removeStudentCode('${c}')">×</button>
                `;
                mainList.appendChild(item);
            });
        } else {
            document.getElementById('mainAttachedBlock').style.display = 'none';
            qtyField.value = 0;
        }
    };

    // === ОТПРАВКА ФОРМЫ ===
    const form = document.getElementById('bookRequestForm');
    if (form) {
        form.addEventListener('submit', function(e) {
            e.preventDefault();

            // Проверка книги
            if (!selectedBookId) {
                showError('Выберите книгу');
                return;
            }

            // Количество определяется по кодам
            const codes = Array.from(studentScannedCodes);
            if (codes.length === 0) {
                showError('Прикрепите хотя бы один экземпляр');
                return;
            }

            // Показываем подтверждение
            const confirmMessage = document.getElementById('confirmMessage');
            confirmMessage.textContent = `Вы хотите запросить ${codes.length} экз. книги?`;
            const confirmModal = new bootstrap.Modal(document.getElementById('confirmQuantityModal'));
            confirmModal.show();
        });
    }

    // Подтверждение количества
    document.getElementById('confirmQuantityBtn').addEventListener('click', function() {
        const confirmModalElement = document.getElementById('confirmQuantityModal');
        const confirmModal = bootstrap.Modal.getInstance(confirmModalElement);
        confirmModal.hide();
        
        const codes = Array.from(studentScannedCodes);
        document.getElementById('copy_codes_hidden').value = codes.join(',');
        document.getElementById('quantity_hidden').value = codes.length;

        const submitBtn = form.querySelector('button[type="submit"]');
        const origText = submitBtn.innerHTML;
        submitBtn.innerHTML = '<i class="bi bi-hourglass-split"></i> Отправка...';
        submitBtn.disabled = true;

        fetch('/request-book', {
            method: 'POST',
            body: new FormData(form)
        })
        .then(r => r.text().then(text => ({ ok: r.ok, text })))
        .then(res => {
            if (res.ok) {
                showSuccessModal(res.text);
                form.reset();
                studentScannedCodes.clear();
                document.getElementById('mainAttachedBlock').style.display = 'none';
                bookSearchInput.value = '';
                selectedBookId = null;
                qtyField.value = 0;
                qtyPlus.disabled = true;
                qtyMinus.disabled = true;
                qtyHint.textContent = 'Сначала выберите книгу';
            } else {
                showError(res.text || 'Ошибка сервера');
            }
        })
        .catch(err => showError('Ошибка отправки: ' + err.message))
        .finally(() => {
            submitBtn.innerHTML = origText;
            submitBtn.disabled = false;
        });
    });

    function showSuccessModal(message) {
        // Извлекаем ID из сообщения
        const match = message.match(/#(\d+)/);
        const requestId = match ? match[1] : '';
        
        document.getElementById('requestId').textContent = requestId;
        const successModal = new bootstrap.Modal(document.getElementById('successModal'));
        successModal.show();
    }

    function showError(message) {
        document.getElementById('errorModalBody').textContent = message;
        const errorModal = new bootstrap.Modal(document.getElementById('errorModal'));
        errorModal.show();
    }

    // Кнопка проверки статуса
    document.getElementById('checkStatusBtn').addEventListener('click', function() {
        window.location.href = '/check-status';
    });
});
