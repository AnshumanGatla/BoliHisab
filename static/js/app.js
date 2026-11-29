document.addEventListener('DOMContentLoaded',()=>{
  const path=location.pathname;
  document.querySelectorAll('.nav-link').forEach(link=>{if((path==='/'&&link.dataset.page==='dashboard')||(path.startsWith('/customers')&&link.dataset.page==='customers')||(path.startsWith('/transactions')&&link.dataset.page==='transactions'))link.classList.add('active')});
  const menu=document.getElementById('menuButton');menu?.addEventListener('click',()=>document.querySelector('.sidebar').classList.toggle('open'));
  function toast(message,error=false){const el=document.getElementById('toast');if(!el)return;el.textContent=message;el.className='toast show'+(error?' error':'');setTimeout(()=>el.className='toast',3500)}
  window.boliToast=toast;
  window.boliPerformance=[];
  document.getElementById('clearConversation')?.addEventListener('click',()=>{const box=document.getElementById('conversationMessages');if(box)box.replaceChildren()});

  const modal=document.getElementById('customerModal');
  const openModal=()=>{if(modal){modal.hidden=false;modal.querySelector('input')?.focus()}};
  document.getElementById('openCustomerModal')?.addEventListener('click',openModal);
  ['closeCustomerModal','cancelCustomerModal'].forEach(id=>document.getElementById(id)?.addEventListener('click',()=>modal.hidden=true));
  modal?.addEventListener('click',event=>{if(event.target===modal)modal.hidden=true});
  document.getElementById('customerForm')?.addEventListener('submit',async event=>{
    event.preventDefault();const form=event.currentTarget;const data=Object.fromEntries(new FormData(form));
    try{const response=await fetch('/api/customers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await response.json();if(!response.ok)throw new Error(result.error||'Could not create customer');if(result.duplicate){toast('A customer with this name already exists');setTimeout(()=>location.href='/customers/'+result.customer.id,500)}else{toast('Customer created successfully');setTimeout(()=>location.href='/customers/'+result.customer.id,500)}}catch(error){toast(error.message,true)}
  });

  let pending=null;
  function money(paise){const value=Math.abs(paise)/100;return (paise<0?'−':'')+'₹'+value.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})}
  function showConfirmation(result){
    pending={customerId:result.customer.id,customerName:result.customer_name,transactionType:result.transaction_type,amountPaise:result.amount_paise,requestId:result.confirmation_id,previous:result.previous_balance_paise,updated:result.updated_balance_paise};
    document.getElementById('recognizedText').hidden=false;
    document.getElementById('recognizedText').textContent=`Recognized: ${result.transaction_type==='credit'?'Credit':'Repayment'} · ${result.customer_name} · ${money(result.amount_paise)}`;
    document.getElementById('confirmationTitle').textContent=`${result.transaction_type==='credit'?'Add':'Record repayment'} ${money(result.amount_paise)} ${result.transaction_type==='credit'?'credit':'repayment'} for ${result.customer_name}?`;
    document.getElementById('previousBalance').textContent=money(result.previous_balance_paise);document.getElementById('updatedBalance').textContent=money(result.updated_balance_paise);
    document.getElementById('confirmationPanel').hidden=false;document.getElementById('confirmationPanel').scrollIntoView({behavior:'smooth',block:'nearest'});
  }
  function cancelConfirmation(){pending=null;document.getElementById('confirmationPanel').hidden=true;document.getElementById('recognizedText').hidden=true}
  async function interpret(text){
    try{document.getElementById('voiceState')&&(document.getElementById('voiceState').textContent='Processing');const response=await fetch('/api/interpret',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});const result=await response.json();if(!response.ok)throw new Error(result.error||'Could not interpret command');document.getElementById('recognizedText').hidden=false;document.getElementById('recognizedText').textContent='Recognized: '+text;if(result.intent==='balance'){toast(`${result.customer.name} owes ${money(result.balance_paise)}`);document.getElementById('voiceState')&&(document.getElementById('voiceState').textContent='Ready');if('speechSynthesis' in window)speechSynthesis.speak(new SpeechSynthesisUtterance(`${result.customer.name} owes ${money(result.balance_paise)} rupees`));return}showConfirmation(result)}catch(error){toast(error.message,true);document.getElementById('voiceState')&&(document.getElementById('voiceState').textContent='Error')}
  }
  window.boliInterpret=async text=>{
    const started=performance.now();
    const clean=text.trim();const lowered=clean.toLowerCase();
    addConversation('user',clean);
    if(pending&&(/^(haan|ha|yes|ok|okay|confirm|save|theek hai)$/.test(lowered)||/\b(haan|yes|confirm|save)\b/.test(lowered))){addConversation('assistant','Confirming and saving the transaction.');document.getElementById('confirmTransaction')?.click();return}
    if(pending&&/^(nahi|na|no|cancel|rukho|mat karo)$/.test(lowered)){addConversation('assistant','Transaction cancelled. No entry was saved.');document.getElementById('cancelTransaction')?.click();speak('Transaction cancelled. No entry was saved.');return}
    try{
      document.getElementById('voiceState')&&(document.getElementById('voiceState').textContent='Processing');
      const response=await fetch('/api/ai/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:clean})});const result=await response.json();
      window.boliPerformance.push(Math.round(performance.now()-started));
      if(!response.ok)throw new Error(result.error||'Could not interpret command');
      if(result.intent==='balance'){const message=result.message||`${result.customer.name} ka outstanding balance ${money(result.balance_paise)} hai.`;addConversation('assistant',message);toast(message);speak(message);return}
      if(result.intent==='daily_summary'||result.intent==='pending_customers'){const message=result.message||'Results received.';addConversation('assistant',message);toast(message);speak(message);return}
      if(result.intent==='customer_confirmation'){
        pending={ai:true,customerName:result.customer_name,kind:'customer'};
        document.getElementById('confirmationTitle').textContent=result.message;
        document.querySelector('.balance-change').hidden=true;
        document.getElementById('confirmationPanel').hidden=false;
        addConversation('assistant',result.message);speak(result.message);return;
      }
      if(result.intent==='transaction_confirmation'){
        const confirmation={customer:result.customer,customer_name:result.customer_name,transaction_type:result.transaction_type,amount_paise:result.amount_paise,previous_balance_paise:result.previous_balance_paise,updated_balance_paise:result.updated_balance_paise,confirmation_id:''};
        showConfirmation(confirmation);pending.ai=true;pending.kind='transaction';
        addConversation('assistant',result.message);speak(result.message);return;
      }
      if(result.intent==='customer_created'||result.intent==='transaction_saved'||result.intent==='cancelled'){
        const message=result.message||'Action completed.';addConversation('assistant',message);toast(message);speak(message);cancelConfirmation();return;
      }
      const message=result.message||result.error||'Please provide more detail.';addConversation('assistant',message);speak(message);
    }catch(error){addConversation('assistant',error.message);toast(error.message,true);speak(error.message);document.getElementById('voiceState')&&(document.getElementById('voiceState').textContent='Error')}
  };
  document.getElementById('commandForm')?.addEventListener('submit',event=>{event.preventDefault();const text=new FormData(event.currentTarget).get('text');if(text)window.boliInterpret(text)});
  document.getElementById('profileCommandForm')?.addEventListener('submit',event=>{event.preventDefault();const input=document.getElementById('profileCommandText');let text=input.value.trim();const name=document.querySelector('.profile-name h1')?.textContent.trim();if(text&&name&&!text.toLowerCase().includes(name.toLowerCase()))text=`${name} ${text}`;if(text)window.boliInterpret(text)});
  document.getElementById('cancelTransaction')?.addEventListener('click',async()=>{
    if(pending?.ai){await fetch('/api/ai/confirm',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirmed:false})});const message='Cancelled. Nothing was saved.';addConversation('assistant',message);speak(message)}
    cancelConfirmation();document.querySelector('.balance-change').hidden=false;
  });
  document.getElementById('confirmTransaction')?.addEventListener('click',async()=>{
    if(!pending)return;
    const button=document.getElementById('confirmTransaction');button.disabled=true;
    try{
      const started=performance.now();
      const response=pending.ai
        ?await fetch('/api/ai/confirm',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirmed:true})})
        :await fetch('/api/transactions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({customer_id:pending.customerId,transaction_type:pending.transactionType,amount_paise:pending.amountPaise,request_id:pending.requestId})});
      const result=await response.json();
      window.boliPerformance.push(Math.round(performance.now()-started));
      if(!response.ok)throw new Error(result.error||'Transaction could not be saved');
      const successMessage=result.message||(result.duplicate?'Transaction was already saved. No duplicate entry was added.':`Transaction saved successfully. Updated outstanding balance is ${money(result.updated_balance_paise)}.`);
      addConversation('assistant',successMessage);toast(successMessage);speak(successMessage);
      if(!result.duplicate){
        const metrics=document.querySelectorAll('.metrics strong');
        if(metrics.length>=4){
          const outstanding=parseFloat((metrics[0].textContent||'0').replace(/[^0-9.-]/g,''))||0;
          const balanceChange=result.updated_balance_paise-result.previous_balance_paise;
          metrics[0].textContent='₹'+(Math.max(0,outstanding+balanceChange/100)).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
          metrics[2].textContent=String(parseInt(metrics[2].textContent||'0',10)+1);
          metrics[3].textContent=String(parseInt(metrics[3].textContent||'0',10)+1);
        }
      }
      cancelConfirmation();
    }catch(error){toast(error.message,true)}finally{button.disabled=false}
  });
  function addConversation(role,text){
    const box=document.getElementById('conversationMessages');if(!box)return;
    const message=document.createElement('div');message.className='message '+role;
    if(role==='assistant'){const avatar=document.createElement('span');avatar.className='message-avatar';avatar.textContent='BH';message.appendChild(avatar)}
    const paragraph=document.createElement('p');paragraph.textContent=text;message.appendChild(paragraph);box.appendChild(message);box.scrollTop=box.scrollHeight;
  }
  function speak(text,language){
    if(!('speechSynthesis' in window))return;
    if(window.boliStopListening)window.boliStopListening();
    speechSynthesis.cancel();
    const utterance=new SpeechSynthesisUtterance(text);
    utterance.lang=language||document.getElementById('voiceLanguage')?.value||'hi-IN';utterance.rate=.98;utterance.pitch=1;
    const state=document.getElementById('voiceState');if(state)state.textContent='Speaking…';
    utterance.onend=()=>{if(state)state.textContent='Ready';if(window.boliAutoListen)window.boliAutoListen()};
    utterance.onerror=()=>{if(state)state.textContent='Ready';if(window.boliAutoListen)window.boliAutoListen()};
    speechSynthesis.speak(utterance);
  }
  window.boliAddConversation=addConversation;window.boliSpeak=speak;
});
