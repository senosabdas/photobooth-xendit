// Shared by the booth and standalone gallery. The server owns quantity and print attempts.
window.watchPaidPrint = function (id, status, qr, onDone) {
  let stopped = false;
  let timer;
  const retry = document.createElement('button');
  retry.type = 'button';
  retry.textContent = 'Coba cetak lagi';
  retry.style.cssText = 'padding:10px 16px;border:0;border-radius:10px;background:#7c3aed;color:white;cursor:pointer';
  retry.hidden = true;
  status.after(retry);

  function show(text, error = false) {
    status.textContent = text;
    status.style.color = error ? '#f87171' : '#4ade80';
  }

  async function check(attempt) {
    if (stopped) return;
    retry.hidden = true;
    const submit = attempt !== undefined;
    if (submit) show('Pembayaran diterima. Mengirim perintah cetak?');
    try {
      const path = submit ? 'submit/' + id + '?attempt=' + attempt : 'status/' + id;
      const response = await fetch('/payment/print/' + path, {
        method: submit ? 'POST' : 'GET', cache: 'no-store',
        signal: AbortSignal.timeout ? AbortSignal.timeout(submit ? 130000 : 12000) : undefined
      });
      if (stopped) return;
      if (response.status === 404) {
        show('Transaksi tidak ditemukan. Jangan bayar ulang. Hubungi petugas. ID ' + id, true);
        return;
      }
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const data = await response.json();
      if (stopped) return;
      if (data.status === 'paid') {
        qr.style.display = 'none';
        if (data.print_status === 'ready') return check(data.attempt);
        if (data.print_status === 'submitted') {
          show('Perintah cetak terkirim untuk ' + data.quantity + ' lembar.');
          timer = setTimeout(onDone, 2500);
          return;
        }
        if (data.print_status === 'failed') {
          show('Sudah dibayar. Perintah cetak gagal. Periksa printer dan hasil cetak sebelum mencoba lagi. ID ' + id, true);
          retry.hidden = false;
          retry.onclick = () => check(data.attempt);
          return;
        }
        show('Pembayaran diterima. Sedang mencetak?');
      } else {
        show('Menunggu pembayaran?');
      }
    } catch (error) {
      if (stopped) return;
      show('Memeriksa ulang status. Jangan bayar ulang. ID ' + id, true);
    }
    timer = setTimeout(check, 2500);
  }

  timer = setTimeout(check, 2000);
  return function stop() {
    stopped = true;
    clearTimeout(timer);
    retry.remove();
  };
};
