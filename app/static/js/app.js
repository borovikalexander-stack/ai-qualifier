// Точка входа клиентских скриптов админки.
// На MVP-этапе функциональность не требуется — файл оставлен для будущих интерактивов.
(function () {
    "use strict";

    var chatPanel = document.querySelector(".chat-panel");
    if (chatPanel) {
        chatPanel.scrollTop = chatPanel.scrollHeight;
    }
})();
