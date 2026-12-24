(() => {
    const select = document.getElementById('model-select');
    if (!select) return;
    const v3 = location.pathname.endsWith('hurricane_live_v3.html');
    const endpoint = '/api/hurricane-live-v' + (v3 ? '3' : '2') + '/models';
    const button = document.createElement('button');
    button.type = 'button'; button.textContent = 'Refresh available models';
    const status = document.createElement('span'); status.setAttribute('role','status'); status.style.marginLeft='8px'; status.style.fontSize='12px';
    select.after(button,status);
    const busy = () => select.disabled || (typeof preparing !== 'undefined' && preparing) || (typeof beginning !== 'undefined' && beginning) || (typeof session !== 'undefined' && session);
    button.onclick = async () => {
        if (busy()) {status.textContent='Start a new walk to change models.';return;}
        button.disabled=true; status.textContent='Refreshing…';
        try {
            const response=await fetch(endpoint,{cache:'no-store'});
            if(!response.ok) throw Error('Cannot refresh models.');
            const {models}=await response.json();
            if(busy()) {status.textContent='Start a new walk to change models.';return;}
            const selected=select.value;
            select.replaceChildren(...models.map(name=>new Option(name,name)));
            if(models.includes(selected)) select.value=selected;
            else select.dispatchEvent(new Event('input',{bubbles:true}));
            status.textContent=models.length+' models available';
        } catch(e) {status.textContent=e.message;} finally {button.disabled=false;}
    };
})();
