const GITHUB_OWNER = 'USERNAME_GITHUB_ANDA';
const GITHUB_REPO = 'youtube-autopost';
const WORKFLOW_FILE = 'autopost.yml';
const BRANCH = 'main';
// Pilihan hari: Sun, Mon, Tue, Wed, Thu, Fri, Sat (singkatan Inggeris)
// Contoh 4 kali seminggu: Ahad, Isnin, Rabu, Jumaat
const HARI_AKTIF = ['Sun', 'Mon', 'Wed', 'Fri'];
const ZON_MASA = 'Asia/Kuala_Lumpur';

function triggerYouTubeAutoPost() {
  const hariIni = Utilities.formatDate(new Date(), ZON_MASA, 'EEE');
  if (!HARI_AKTIF.includes(hariIni)) {
    Logger.log(`Hari ini (${hariIni}), bukan hari jadual. Langkau.`);
    return;
  }

  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) {
    throw new Error('GITHUB_TOKEN tiada dalam Script Properties.');
  }

  const url = `https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/actions/workflows/${WORKFLOW_FILE}/dispatches`;
  const options = {
    method: 'post',
    contentType: 'application/json',
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'GoogleAppsScript'
    },
    payload: JSON.stringify({ ref: BRANCH }),
    muteHttpExceptions: true
  };

  const res = UrlFetchApp.fetch(url, options);
  const code = res.getResponseCode();

  if (code === 204) {
    Logger.log(`Berjaya trigger workflow pada ${hariIni} (HTTP 204).`);
  } else {
    throw new Error(`Gagal trigger workflow (HTTP ${code}): ${res.getContentText()}`);
  }
}

// Jalankan fungsi ini SEKALI SAHAJA untuk pasang trigger harian sekitar 8:00 malam MYT
function pasangTrigger() {
  // Padam trigger lama bagi fungsi ini supaya tidak berganda jika tertekan dua kali
  ScriptApp.getProjectTriggers().forEach((t) => {
    if (t.getHandlerFunction() === 'triggerYouTubeAutoPost') {
      ScriptApp.deleteTrigger(t);
    }
  });

  ScriptApp.newTrigger('triggerYouTubeAutoPost')
    .timeBased()
    .everyDays(1)
    .atHour(20)
    .nearMinute(0)
    .inTimezone(ZON_MASA)
    .create();

  Logger.log('Trigger harian berjaya dipasang sekitar jam 8:00 malam MYT.');
}
