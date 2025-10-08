(function(){
    const script = document.currentScript;
    const origin = script.getAttribute('data-origin') || (location.origin);
    const company = script.getAttribute('data-company') || 'greenglow';
    const width = script.getAttribute('data-width') || '360px';
    const height = script.getAttribute('data-height') || '520px';
    const iframe = document.createElement('iframe');
    iframe.src = origin + '/widget?company_id=' + encodeURIComponent(company);
    iframe.style.border = '0';
    iframe.style.width = width;
    iframe.style.height = height;
    iframe.style.borderRadius = '16px';
    iframe.allow = 'clipboard-read; clipboard-write';
    script.parentNode.insertBefore(iframe, script);
})();