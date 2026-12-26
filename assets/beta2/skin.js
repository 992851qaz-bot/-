/* beta2 專用：外觀設定和 echo.html 分開存（這裡預設是白紙），其他設定與紀錄兩邊共用 */
(function () {
  'use strict';
  const own = (key) => (key === 'gzbeta_theme' ? 'gzbeta_theme2' : key), { read, write } = GZ;
  GZ.read = (key, fallback) => read(own(key), key === 'gzbeta_theme' ? 'light' : fallback);
  GZ.write = (key, value) => write(own(key), value);
})();
