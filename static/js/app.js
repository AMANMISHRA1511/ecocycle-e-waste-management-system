function toggleMenu(){document.getElementById('navLinks')?.classList.toggle('open')}
function fillDemoLogin(role){
 const accounts={citizen:'citizen@ecocycle.local',admin:'admin@ecocycle.local',collector:'collector@ecocycle.local',recycler:'recycler@ecocycle.local'};
 const email=document.getElementById('loginEmail'),password=document.getElementById('loginPassword');
 if(email)email.value=accounts[role]||accounts.citizen;if(password)password.value='Demo@123';
}
function showToast(message){let t=document.getElementById('toast');if(!t)return;t.textContent=message;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2600)}
document.addEventListener('DOMContentLoaded',()=>{
 const input=document.getElementById('imageInput'),preview=document.getElementById('imagePreview');
 if(input&&preview){input.addEventListener('change',event=>{const file=event.target.files[0];if(!file)return;const reader=new FileReader();reader.onload=e=>preview.innerHTML=`<img src="${e.target.result}" alt="Selected e-waste image">`;reader.readAsDataURL(file)})}
});
