/* « Choisir ma formule » : commande côté serveur, widget KKiaPay, confirmation.
 *
 * Le navigateur n'envoie qu'un code de formule. Le montant, la clé publique et
 * l'identifiant de commande (partnerId) viennent du serveur ; l'accès premium
 * n'est accordé qu'après vérification de la transaction auprès de KKiaPay.
 */
(function () {
  'use strict';
  var main = document.querySelector('.subscription-page');
  var feedback = document.getElementById('subscription-feedback');
  if (!main || !feedback) return;
  var csrf = main.getAttribute('data-csrf') || '';
  var buttons = Array.prototype.slice.call(document.querySelectorAll('.plan-choose'));
  var current = null; // commande en cours de paiement
  var listening = false;

  function say(text, isError) {
    feedback.textContent = text;
    feedback.classList.toggle('is-error', !!isError);
  }

  function busy(on) {
    buttons.forEach(function (b) { b.disabled = on; });
  }

  function newKey() {
    if (window.crypto && window.crypto.randomUUID) return window.crypto.randomUUID();
    return 'k' + Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
  }

  function post(url, body) {
    return fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
      body: JSON.stringify(body)
    });
  }

  function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  async function confirmPayment(order, transactionId) {
    say('Paiement reçu. Vérification auprès de KKiaPay…');
    busy(true);
    var url = '/api/public/payments/orders/' + encodeURIComponent(order) + '/confirm';
    for (var attempt = 0; attempt < 4; attempt++) {
      var response;
      try {
        response = await post(url, { transaction_id: String(transactionId) });
      } catch (e) {
        response = null;
      }
      if (response && response.ok) {
        window.location.assign('/profil/abonnement?etat=paye');
        return;
      }
      if (response && response.status !== 503) break;
      await wait(1500 * (attempt + 1));
    }
    busy(false);
    say('Nous n’avons pas encore pu confirmer ce paiement. Si vous avez été débité, '
      + 'votre accès sera activé dès que KKiaPay nous le confirme. Référence : '
      + String(transactionId), true);
  }

  function listen() {
    if (listening || typeof window.addSuccessListener !== 'function') return;
    listening = true;
    window.addSuccessListener(function (data) {
      var tx = data && (data.transactionId || data.transaction_id);
      if (current && tx) confirmPayment(current, tx);
    });
    if (typeof window.addFailedListener === 'function') {
      window.addFailedListener(function () {
        busy(false);
        say('Le paiement n’a pas abouti. Aucun montant n’a été validé : vous pouvez réessayer.', true);
      });
    }
  }

  async function choose(button) {
    if (typeof window.openKkiapayWidget !== 'function') {
      say('Le module de paiement ne s’est pas chargé. Vérifiez votre connexion puis rechargez la page.', true);
      return;
    }
    busy(true);
    say('Préparation de votre commande…');
    var response;
    try {
      response = await post('/api/public/subscriptions/checkout', {
        plan_code: button.getAttribute('data-plan') || '',
        idempotency_key: newKey()
      });
    } catch (e) {
      response = null;
    }
    if (!response || !response.ok) {
      busy(false);
      say(response && response.status === 401
        ? 'Votre session a expiré. Reconnectez-vous puis réessayez.'
        : 'La commande n’a pas pu être créée. Réessayez dans un instant.', true);
      return;
    }
    var checkout = await response.json();
    var pay = checkout.payment || {};
    current = checkout.order && checkout.order.id;
    listen();
    var options = {
      amount: pay.amount_xof,
      key: pay.public_key,
      sandbox: !!pay.sandbox,
      partnerId: pay.partner_id,
      position: 'center',
      theme: '#F97316'
    };
    if (pay.callback_url) options.callback = pay.callback_url;
    window.openKkiapayWidget(options);
    busy(false);
    say('Finalisez le paiement dans la fenêtre KKiaPay.');
  }

  buttons.forEach(function (button) {
    button.addEventListener('click', function () { choose(button); });
  });
})();
