/* Account deletion: two explicit steps before the existing POST is sent.
 * Native <dialog> keeps the flow usable without a JS framework; the <noscript>
 * fallback form in the markup preserves the no-JS path and its single confirm.
 */
(function () {
  var open = document.querySelector('[data-open-delete]');
  var dialog = document.getElementById('account-delete-dialog');
  if (!open || !dialog) return;

  var input = document.getElementById('delete-confirm-text');
  var confirm = document.getElementById('delete-confirm-button');
  var close = dialog.querySelector('[data-close-delete]');

  open.addEventListener('click', function () {
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
    if (input) input.focus();
  });

  if (input && confirm) {
    input.addEventListener('input', function () {
      confirm.disabled = input.value.trim().toUpperCase() !== 'SUPPRIMER';
    });
  }

  if (close) close.addEventListener('click', function () {
    if (typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
  });

  dialog.addEventListener('click', function (event) {
    if (event.target === dialog && typeof dialog.close === 'function') dialog.close();
  });
})();
