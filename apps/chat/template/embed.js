(function() {
const chatButtonHtml=
`<div class="maxkb-chat-button" >
<img style="height:100%;width:100%;" src="{{float_icon}}">
</div>`



const getChatContainerHtml=(protocol,host,token,query,prefix)=>{
 return `<div id="maxkb-chat-container">
<iframe id="maxkb-chat" allow="microphone; fullscreen" src=${protocol}://${host}${prefix}/${token}?mode=embed${query}></iframe>
<div class="maxkb-operate"><div class="maxkb-closeviewport maxkb-viewportnone"><svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 1024 1024" fill="none"><path d="M384.341333 597.205333a42.538667 42.538667 0 0 1 42.666667 42.666667v220.16a21.333333 21.333333 0 0 1-21.333333 21.333333h-42.666667a21.333333 21.333333 0 0 1-21.333333-21.333333v-113.493333l-167.04 167.04a21.333333 21.333333 0 0 1-30.165334 0l-30.165333-30.208a21.333333 21.333333 0 0 1 0-30.165334l170.709333-170.666666H163.669333a21.333333 21.333333 0 0 1-21.333333-21.333334v-42.666666a21.333333 21.333333 0 0 1 21.333333-21.333334h220.672zM849.92 110.506667a21.333333 21.333333 0 0 1 30.165333 0l30.165334 30.165333a21.333333 21.333333 0 0 1 0 30.165333l-170.709334 170.666667h121.344a21.333333 21.333333 0 0 1 21.333334 21.333333v42.666667a21.333333 21.333333 0 0 1-21.333334 21.333333h-220.672a42.538667 42.538667 0 0 1-42.666666-42.666666v-220.16a21.333333 21.333333 0 0 1 21.333333-21.333334h42.666667a21.333333 21.333333 0 0 1 21.333333 21.333334v113.493333l167.04-166.997333z" fill="{{header_font_color}}"/></svg></div>
<div class="maxkb-openviewport">
<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 1024 1024" fill="none"><path d="M366.165333 593.749333a21.333333 21.333333 0 0 1 30.208 0l30.165334 30.165334a21.333333 21.333333 0 0 1 0 30.208l-170.752 170.666666H377.173333a21.333333 21.333333 0 0 1 21.333334 21.333334v42.666666a21.333333 21.333333 0 0 1-21.333334 21.333334H156.458667a42.538667 42.538667 0 0 1-42.666667-42.666667v-220.16a21.333333 21.333333 0 0 1 21.333333-21.333333h42.666667a21.333333 21.333333 0 0 1 21.333333 21.333333v113.493333l167.04-167.04z m500.992-480a42.538667 42.538667 0 0 1 42.666667 42.666667v220.16a21.333333 21.333333 0 0 1-21.333333 21.333333h-42.666667a21.333333 21.333333 0 0 1-21.333333-21.333333v-113.493333l-167.04 167.04a21.333333 21.333333 0 0 1-30.165334 0l-30.165333-30.165334a21.333333 21.333333 0 0 1 0-30.165333l170.709333-170.666667h-121.344a21.333333 21.333333 0 0 1-21.333333-21.333333v-42.666667a21.333333 21.333333 0 0 1 21.333333-21.333333h220.672z" fill="{{header_font_color}}"/></svg></div>
<div class="maxkb-chat-close"><svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 1024 1024" fill="none"><path d="M509.525333 447.104L796.16 160.426667a21.333333 21.333333 0 0 1 30.165333 0l30.165334 30.165333a21.333333 21.333333 0 0 1 0 30.165333l-286.634667 286.634667 286.634667 286.592a21.333333 21.333333 0 0 1 0 30.165333l-30.165334 30.208a21.333333 21.333333 0 0 1-30.165333 0l-286.634667-286.634666-286.592 286.634666a21.333333 21.333333 0 0 1-30.165333 0l-30.165333-30.165333a21.333333 21.333333 0 0 1 0-30.208l286.592-286.592-286.592-286.634667a21.333333 21.333333 0 0 1 0-30.165333l30.165333-30.165333a21.333333 21.333333 0 0 1 30.165333 0l286.592 286.634666z" fill="{{header_font_color}}"/></svg>
 </div></div>
`
}
const initChat=(root)=>{
  // 添加对话icon
  root.insertAdjacentHTML("beforeend",chatButtonHtml)
  // 添加对话框
  root.insertAdjacentHTML('beforeend',getChatContainerHtml('{{protocol}}','{{host}}','{{token}}','{{query}}','{{prefix}}'))
  // 按钮元素
  const chat_button=root.querySelector('.maxkb-chat-button')
  const chat_button_img=root.querySelector('.maxkb-chat-button > img')
  //  对话框元素
  const chat_container=root.querySelector('#maxkb-chat-container')
  const viewport=root.querySelector('.maxkb-openviewport')
  const closeviewport=root.querySelector('.maxkb-closeviewport')
  const close_func=()=>{
    chat_container.style['display']=chat_container.style['display']=='block'?'none':'block'
    chat_button.style['display']=chat_container.style['display']=='block'?'none':'block'
  }
  close_icon=chat_container.querySelector('.maxkb-chat-close')
  chat_button.onclick = close_func
  close_icon.onclick=close_func
  const viewport_func=()=>{
    if(chat_container.classList.contains('maxkb-enlarge')){
      chat_container.classList.remove("maxkb-enlarge");
      viewport.classList.remove('maxkb-viewportnone')
      closeviewport.classList.add('maxkb-viewportnone')
    }else{
      chat_container.classList.add("maxkb-enlarge");
      viewport.classList.add('maxkb-viewportnone')
      closeviewport.classList.remove('maxkb-viewportnone')
    }
  }
     const drag=(e)=>{
            if (['touchmove','touchstart'].includes(e.type)) {
             chat_button.style.top=(e.touches[0].clientY-chat_button_img.naturalHeight/2)+'px'
             chat_button.style.left=(e.touches[0].clientX-chat_button_img.naturalWidth/2)+'px'
          } else {
             chat_button.style.top=(e.y-chat_button_img.naturalHeight/2)+'px'
             chat_button.style.left=(e.x-chat_button_img.naturalWidth/2)+'px'
          }
            chat_button.style.width =chat_button_img.naturalWidth+'px'
            chat_button.style.height =chat_button_img.naturalHeight+'px'
        }
  if({{is_draggable}}){
  chat_button.addEventListener("drag",drag)
  chat_button.addEventListener("dragover",(e)=>{
             e.preventDefault()
   })
  chat_button.addEventListener("dragend",drag)
  chat_button.addEventListener("touchstart",drag)
  chat_button.addEventListener("touchmove",drag)
  }
  viewport.onclick=viewport_func
  closeviewport.onclick=viewport_func
}
function initMaxkb(){
  const maxkb=document.createElement('div')
  const root=document.createElement('div')
  const maxkbId = 'maxkb-'+'{{max_kb_id}}'
  root.id=maxkbId
  initMaxkbStyle(maxkb, maxkbId)
  maxkb.appendChild(root)
  document.body.appendChild(maxkb)
  initChat(root)
}


// 初始化全局样式
function initMaxkbStyle(root, maxkbId){
  style=document.createElement('style')
  style.type='text/css'
  style.innerText=  `
  /* 放大 */
  #maxkb .maxkb-enlarge {
      width: 50%!important;
      height: 100%!important;
      bottom: 0!important;
      right: 0 !important;
  }
  @media only screen and (max-width: 768px){
  #maxkb .maxkb-enlarge {
      width: 100%!important;
      height: 100%!important;
      right: 0 !important;
      bottom: 0!important;
  }
  }

  #maxkb-chat-container {
        width: 460px;
        height: 680px;
        display:none;
      }
 @media only screen and (max-height: 680px) {
  #maxkb-chat-container{
    height: 600px}
 }
  @media only screen and (max-width: 768px) {
        #maxkb-chat-container {
          width: 100%;
          height: 70%;
          right: 0 !important;
        }
      }

      #maxkb .maxkb-chat-button{
        position: fixed;
        {{x_type}}: {{x_value}}px;
        {{y_type}}: {{y_value}}px;
        cursor: pointer;
        z-index:10000;
    }
    #maxkb #maxkb-chat-container{
        z-index:10000;position: relative;
              border-radius: 8px;
              border: 1px solid #ffffff;
              background: linear-gradient(188deg, rgba(235, 241, 255, 0.20) 39.6%, rgba(231, 249, 255, 0.20) 94.3%), #EFF0F1;
              box-shadow: 0px 4px 8px 0px rgba(31, 35, 41, 0.10);
              position: fixed;bottom: 16px;right: 16px;overflow: hidden;
    }

     /* 与对话头部按钮一致：56px 头部内垂直居中，18px 图标 + 4px 内边距，按钮间距 4px */
     #maxkb #maxkb-chat-container .maxkb-operate{
     top: 15px;
     right: 12px;
     position: absolute;
     display: flex;
     align-items: center;
     gap: 4px;
     }
    #maxkb #maxkb-chat-container .maxkb-operate > div{
            padding: 4px;
            line-height: 0;
            border-radius: 6px;
    }
    /* 悬停灰底，与对话头部文字按钮一致 */
    #maxkb #maxkb-chat-container .maxkb-operate > div:hover{
            background: rgba(31, 35, 41, 0.1);
    }
    #maxkb #maxkb-chat-container .maxkb-operate svg{
            display: block;
    }
    #maxkb #maxkb-chat-container .maxkb-operate .maxkb-chat-close{
            cursor: pointer;
    }
    #maxkb #maxkb-chat-container .maxkb-operate .maxkb-openviewport{

            cursor: pointer;
    }
    #maxkb #maxkb-chat-container .maxkb-operate .maxkb-closeviewport{

      cursor: pointer;
    }
    #maxkb #maxkb-chat-container .maxkb-viewportnone{
      display:none;
    }
    #maxkb #maxkb-chat-container #maxkb-chat{
     height:100%;
     width:100%;
     border: none;
}
    #maxkb #maxkb-chat-container {
                animation: appear .4s ease-in-out;
              }
              @keyframes appear {
                from {
                  height: 0;;
                }

                to {
                  height: 600px;
                }
              }`
      .replaceAll('#maxkb ',`#${maxkbId} `)
  root.appendChild(style)
}

function embedChatbot() {
  white_list_str='{{white_list_str}}'
  white_list=white_list_str.split(',')

  if ({{is_auth}}&&({{white_active}}?white_list.includes(window.location.origin):true)) {
    // 初始化maxkb智能小助手
    initMaxkb()
  } else console.error('invalid parameter')
}
window.addEventListener('load',embedChatbot)
})();