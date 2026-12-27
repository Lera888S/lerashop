(() => {
  const digits = value => value.replace(/\D/g, '');
  document.querySelectorAll('[data-mask="passport"]').forEach(input => {
    const format = value => {
      const raw = digits(value).slice(0, 10);
      return raw.length > 4 ? `${raw.slice(0, 4)} ${raw.slice(4)}` : raw;
    };
    input.addEventListener('input', () => { input.value = format(input.value); });
    input.value = format(input.value);
  });
  document.querySelectorAll('[data-mask="phone"]').forEach(input => {
    const format = value => {
      let raw = digits(value).slice(0, 15);
      if (!raw) return '';
      if (raw[0] === '8') raw = `7${raw.slice(1)}`;
      if (raw[0] !== '7') raw = `7${raw}`;
      raw = raw.slice(0, 11);
      let result = '+7';
      if (raw.length > 1) result += ` ${raw.slice(1, 4)}`;
      if (raw.length > 4) result += ` ${raw.slice(4, 7)}`;
      if (raw.length > 7) result += `-${raw.slice(7, 9)}`;
      if (raw.length > 9) result += `-${raw.slice(9, 11)}`;
      return result;
    };
    input.addEventListener('input', () => { input.value = format(input.value); });
    input.value = format(input.value);
  });
  document.querySelectorAll('form[data-confirm]').forEach(form => {
    form.addEventListener('submit', event => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });
})();
