document.addEventListener('DOMContentLoaded',()=>{
  const button=document.getElementById('micButton');const state=document.getElementById('voiceState');const help=document.getElementById('voiceHelp');const language=document.getElementById('voiceLanguage');
  if(!button)return;
  const SpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SpeechRecognition){button.disabled=true;button.title='Voice recognition is unavailable';state.textContent='Voice unavailable';help.textContent='Use Chrome or Edge for microphone voice. Typed commands remain available.';return}
  const recognition=new SpeechRecognition();recognition.continuous=true;recognition.interimResults=true;
  let active=false,starting=false,lastFinal='',lastFinalAt=0,manualStop=false;
  function setState(text){state.textContent=text;button.classList.toggle('listening',text==='Listening…');button.classList.toggle('speaking',text==='Speaking…');button.classList.toggle('processing',text==='Thinking…')}
  function startListening(){
    if(starting||active||manualStop||speechSynthesis?.speaking)return;
    if(!navigator.mediaDevices?.getUserMedia){setState('Unsupported');help.textContent='Microphone access is unavailable here. Use typed commands.';return}
    starting=true;recognition.lang=language?.value||'hi-IN';
    try{recognition.start();button.title='Stop listening'}catch(error){starting=false}
  }
  function stopListening(){
    manualStop=false;
    if(active){try{recognition.stop()}catch(error){}}
  }
  window.boliStartListening=()=>{manualStop=false;startListening()};window.boliStopListening=()=>{try{recognition.stop()}catch(error){}};window.boliStopConversation=()=>{manualStop=true;window.boliStopListening();speechSynthesis?.cancel();setState('Ready')};
  button.addEventListener('click',()=>{
    if(active||starting){manualStop=true;window.boliStopListening();setState('Ready');button.title='Start voice input';return}
    if(speechSynthesis?.speaking){window.boliStopConversation();return}
    manualStop=false;startListening()
  });
  recognition.onstart=()=>{starting=false;active=true;setState('Listening…')};
  recognition.onresult=event=>{
    let interim='',final='';for(let i=event.resultIndex;i<event.results.length;i++){const text=event.results[i][0].transcript.trim();if(event.results[i].isFinal)final+=text+' ';else interim+=text}
    if(interim){document.getElementById('recognizedText').hidden=false;document.getElementById('recognizedText').textContent='Listening: '+interim}
    if(final){
      final=final.replace(/\s+/g,' ').trim();
      const now=performance.now();
      if(final&&!(final===lastFinal&&now-lastFinalAt<1200)){
        lastFinal=final;lastFinalAt=now;
        active=false;try{recognition.stop()}catch(error){}
        setState('Thinking…');document.getElementById('commandText').value=final;document.getElementById('recognizedText').textContent='Heard: '+final;if(window.boliInterpret)window.boliInterpret(final)
      }
    }
  };
  recognition.onerror=event=>{
    active=false;starting=false;
    if(event.error==='aborted'||event.error==='no-speech'){setState('Ready');return}
    if(event.error==='not-allowed'||event.error==='service-not-allowed'){setState('Permission denied');help.textContent='Allow microphone access in browser settings, or use typed commands.'}
    else if(event.error==='network'){setState('Network error');help.textContent='Browser voice recognition could not reach its network service. Typed commands remain available.'}
    else{setState('Voice error');help.textContent='Speech recognition stopped. Tap the microphone to try again.'}
  };
  recognition.onend=()=>{active=false;starting=false;if(!manualStop&&state.textContent==='Listening…')setState('Ready')};
  window.boliAutoListen=()=>{if(!manualStop)setTimeout(startListening,80)}
});
