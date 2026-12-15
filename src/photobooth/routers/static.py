import html as html_lib
import logging
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, Response

from .. import USERDATA_PATH

logger = logging.getLogger(__name__)
static_router = APIRouter(tags=["static"])

_WEB_PATH = Path(__file__).parent.parent.parent.resolve() / "web"
_SPA_INDEX = _WEB_PATH / "frontend" / "index.html"
_GATE_INDEX = _WEB_PATH / "gate" / "index.html"
_WELCOME_INDEX = _WEB_PATH / "welcome" / "index.html"
_SELECT_INDEX = _WEB_PATH / "select" / "index.html"
_THEME_INDEX = _WEB_PATH / "theme" / "index.html"
_LAYOUT_EDITOR_INDEX = _WEB_PATH / "layout-editor" / "index.html"
_QRPAGE_INDEX = _WEB_PATH / "qrpage" / "index.html"
_FLIPBOOK_LEARN_INDEX = _WEB_PATH / "flipbook_learn" / "index.html"
_HOLOGRAM_LEARN_INDEX = _WEB_PATH / "hologram_learn" / "index.html"
_GALLERY_INDEX = _WEB_PATH / "gallery" / "index.html"
_UI_SETTINGS_INDEX = _WEB_PATH / "ui-settings" / "index.html"
_PRINTER_SETUP_INDEX = _WEB_PATH / "printer-setup" / "index.html"
_VOUCHER_ADMIN_INDEX = _WEB_PATH / "voucher-admin" / "index.html"
_CAMERA_SETTINGS_INDEX = _WEB_PATH / "camera-settings" / "index.html"
_PROCESSING_SETTINGS_INDEX = _WEB_PATH / "processing-settings" / "index.html"
_SUPERZOOM_SETTINGS_INDEX = _WEB_PATH / "superzoom-settings" / "index.html"
_SUPERZOOM_BOOTH_INDEX = _WEB_PATH / "superzoom-booth" / "index.html"
_ONLINE_GALLERY_INDEX = _WEB_PATH / "online-gallery" / "index.html"
_GROUP_MANAGER_INDEX = _WEB_PATH / "group-manager" / "index.html"
_SHARE_SETTINGS_INDEX = _WEB_PATH / "share-settings" / "index.html"
_ANALYTICS_INDEX = _WEB_PATH / "analytics" / "index.html"
_CARD_EDITOR_INDEX = _WEB_PATH / "card-editor" / "index.html"
_EVENT_MODE_INDEX = _WEB_PATH / "event-mode" / "index.html"
_GENERAL_SETTINGS_INDEX = _WEB_PATH / "general-settings" / "index.html"
_AR_EXPERIENCE_INDEX = _WEB_PATH / "ar-experience" / "index.html"
_FILTER_LAB_INDEX = _WEB_PATH / "filter-lab" / "index.html"

_ITEMPRESENTER_CSS = """<style>
/* ── Item presenter: fit portrait/strip images within viewport ── */
.galleryimagedetail .q-img {
  max-height: 80vh !important;
  max-width: 90vw !important;
  margin: 0 auto !important;
}
.galleryimagedetail .q-img__image {
  object-fit: contain !important;
}
/* Keep carousel slide centred */
.galleryimagedetail .q-carousel__slide {
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  overflow: hidden !important;
}
/* Video items in item presenter */
.galleryimagedetail video {
  max-height: 80vh !important;
  max-width: 90vw !important;
  margin: 0 auto !important;
  display: block !important;
  border-radius: 8px;
}
</style>
<script>
// Enable autoplay+loop on every <video> that appears in the DOM (Vue item presenter renders
// <video> without autoplay attributes, so boomerang doesn't play after capture). Muted is
// required for browser-allowed autoplay; the user can unmute via the on-screen controls.
(function(){
  function _enableAutoplay(v){
    if(v._pbAutoplayApplied)return;
    v._pbAutoplayApplied=true;
    v.autoplay=true;v.loop=true;v.muted=true;v.controls=true;v.playsInline=true;
    v.setAttribute('autoplay','');v.setAttribute('loop','');
    v.setAttribute('muted','');v.setAttribute('playsinline','');
    try{var p=v.play();if(p&&p.catch)p.catch(function(){});}catch(e){}
  }
  function _scan(root){
    if(!root||!root.querySelectorAll)return;
    var vs=root.querySelectorAll('video');
    for(var i=0;i<vs.length;i++)_enableAutoplay(vs[i]);
  }
  function _start(){
    _scan(document);
    var obs=new MutationObserver(function(muts){
      for(var i=0;i<muts.length;i++){
        var m=muts[i];
        for(var j=0;j<m.addedNodes.length;j++){
          var n=m.addedNodes[j];
          if(n.nodeType!==1)continue;
          if(n.tagName==='VIDEO')_enableAutoplay(n);
          else _scan(n);
        }
      }
    });
    obs.observe(document.body,{childList:true,subtree:true});
  }
  if(document.body)_start();
  else document.addEventListener('DOMContentLoaded',_start);
})();
</script>
<script>
/* Gallery video thumbnail fix:
   Vue SPA renders gallery thumbnails using <video src="/media/thumbnail/...">,
   but the backend returns a JPG frame for video items. The <video> element
   can't render an image, so the thumbnail appears empty. Replace such
   <video> elements with <img> using object-fit:contain (fit-to-box). */
(function(){
  function _isThumbSrc(s){ return /\\/media\\/thumbnail\\//.test(s||''); }
  function _fix(v){
    if(v._pbThumbFixed) return;
    var src = v.getAttribute('src') || v.currentSrc || '';
    if(!_isThumbSrc(src)) return;
    v._pbThumbFixed = true;
    try{ v.pause(); }catch(e){}
    var img = document.createElement('img');
    img.src = src;
    img.alt = '';
    img.loading = 'lazy';
    img.className = v.className || '';
    /* Match the original <video> element's layout exactly so we don't disturb the
       parent grid/flex. Vue renders thumbnails inside an absolute-positioned
       wrapper with padding-bottom for aspect ratio; over-styling here breaks it.
       Just keep width/height/object-fit and let the parent control positioning. */
    img.style.cssText = 'width:100%;height:100%;object-fit:contain;'
      + 'object-position:50% 50%;display:block;background:#0a0a0f;border-radius:inherit;';
    img.onerror = function(){ img.style.opacity = '0.2'; };
    if(v.parentNode) v.parentNode.replaceChild(img, v);
  }
  function _scan(root){
    if(!root||!root.querySelectorAll) return;
    var vs = root.querySelectorAll('video');
    for(var i=0;i<vs.length;i++){
      var src = vs[i].getAttribute('src') || '';
      if(_isThumbSrc(src)) _fix(vs[i]);
    }
  }
  function _start(){
    _scan(document);
    var obs = new MutationObserver(function(muts){
      for(var i=0;i<muts.length;i++){
        var m = muts[i];
        for(var j=0;j<m.addedNodes.length;j++){
          var n = m.addedNodes[j];
          if(n.nodeType !== 1) continue;
          if(n.tagName === 'VIDEO'){
            var s = n.getAttribute('src') || '';
            if(_isThumbSrc(s)) _fix(n);
          } else {
            _scan(n);
          }
        }
        /* attribute changes (Vue may swap src in-place) */
        if(m.type === 'attributes' && m.attributeName === 'src' && m.target && m.target.tagName === 'VIDEO'){
          var s2 = m.target.getAttribute('src') || '';
          if(_isThumbSrc(s2)) _fix(m.target);
        }
      }
    });
    obs.observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['src']});
  }
  if(document.body) _start();
  else document.addEventListener('DOMContentLoaded', _start);
})();
</script>"""

_FRAME_SELECTOR_SCRIPT = """<script src="/hand-trigger.js"></script><script>
(function(){
  // Capture originals before any wrapping
  var _xo=XMLHttpRequest.prototype.open;
  var _xs=XMLHttpRequest.prototype.send;
  var _of=(typeof window.fetch==='function')?window.fetch:null;
  var _cache={};
  var _modalOpen=false;
  var _uiCfg={};
  var _handCfg={};
  window._pbHandTriggerEnabled=function(type){
    return _handCfg.hand_trigger_enabled===true&&(type==='image'||type==='animation');
  };
  window._pbArmHandTrigger=function(cam,content,onTrigger){
    cam.parentElement.dataset.pbHandPreview='';
    if(!window.pbArmHandTrigger)return function(){};
    return window.pbArmHandTrigger(cam,content,_handCfg.hand_trigger_gesture,onTrigger);
  };
  var _actionRe=/\\/api\\/actions\\/(image|collage|multiangle|superzoom)\\/0(\\?.*)?$/;

  // Load uisettings once (used by the Mulai Sekarang overlay to optionally route the
  // live preview through the slot-0 camera). Failure is silent — defaults take over.
  (function(){
    var r=new XMLHttpRequest();
    _xo.call(r,'GET','/api/config');
    r.onload=function(){
      try{var d=JSON.parse(r.responseText);_uiCfg=d.uisettings||{};_handCfg=d.common||{};}catch(e){}
    };
    _xs.call(r,null);
  })();

  // Resolve the live-stream URL for the "Mulai Sekarang" overlay. When the setting is
  // on and the picked layout has a non-default camera assigned to slot 0, route the
  // preview through that camera so the user sees what will actually shoot the first photo.
  function _startOverlayStreamUrl(opt){
    var defaultUrl='/api/aquisition/stream.mjpg';
    if(_uiCfg.livestream_start_overlay_use_slot0_camera===false)return defaultUrl;
    var cams=opt&&opt.camera_slot_per_capture;
    if(!cams||!cams.length)return defaultUrl;
    var slot0=cams[0];
    if(typeof slot0!=='number'||slot0<0)return defaultUrl;
    return defaultUrl+'?index_device='+slot0;
  }

  // Use raw XHR (original send) to avoid any intercept loops
  function _getOpts(type,cb){
    if(_cache[type]){cb(_cache[type]);return;}
    var r=new XMLHttpRequest();
    _xo.call(r,'GET','/api/booth/capture-options/'+type);
    r.onload=function(){
      try{var d=JSON.parse(r.responseText);_cache[type]=d;cb(d);}catch(e){cb([]);}
    };
    r.onerror=function(){cb([]);};
    _xs.call(r,null);
  }

  // Fire action using original XHR (bypasses all wrappers — no loop risk)
  function _fireAction(actionType,idx){
    window._pbLastAction={type:actionType,idx:idx};
    var r=new XMLHttpRequest();
    _xo.call(r,'GET','/api/actions/'+actionType+'/'+idx);
    _xs.call(r,null);
  }
  window._pbFireAction=_fireAction;

  var _SC=[
    {f:'rgba(239,68,68,0.3)',s:'#ef4444'},{f:'rgba(234,179,8,0.3)',s:'#eab308'},
    {f:'rgba(34,197,94,0.3)',s:'#22c55e'},{f:'rgba(59,130,246,0.3)',s:'#3b82f6'},
    {f:'rgba(168,85,247,0.3)',s:'#a855f7'},{f:'rgba(249,115,22,0.3)',s:'#f97316'},
    {f:'rgba(20,184,166,0.3)',s:'#14b8a6'},{f:'rgba(236,72,153,0.3)',s:'#ec4899'}
  ];
  function _makeSvg(slots,cw,ch,bgColor,frameUrl){
    if(!cw||!ch)return null;
    var sw=Math.max(cw,ch)/120,rx=Math.max(cw,ch)/150,pn=0,p=[];
    p.push('<rect x="0" y="0" width="'+cw+'" height="'+ch+'" fill="'+(bgColor||'#1a1a2e')+'"/>');
    (slots||[]).forEach(function(s){
      if(s.predefined_image){
        if(typeof s.predefined_image==='string'){
          p.push('<image href="'+s.predefined_image+'" x="'+s.pos_x+'" y="'+s.pos_y+'" width="'+s.width+'" height="'+s.height+'" preserveAspectRatio="xMidYMid meet"/>');
        } else {
          p.push('<rect x="'+s.pos_x+'" y="'+s.pos_y+'" width="'+s.width+'" height="'+s.height
            +'" rx="'+rx.toFixed(1)+'" fill="rgba(255,255,255,0.07)" stroke="rgba(255,255,255,0.15)" stroke-width="'+sw.toFixed(1)+'"/>');
        }
      } else {
        var col=_SC[pn%_SC.length];pn++;
        var fs=(Math.min(s.width,s.height)*0.28).toFixed(1);
        p.push('<rect x="'+s.pos_x+'" y="'+s.pos_y+'" width="'+s.width+'" height="'+s.height
          +'" rx="'+rx.toFixed(1)+'" fill="'+col.f+'" stroke="'+col.s+'" stroke-width="'+sw.toFixed(1)+'"/>');
        p.push('<text x="'+(s.pos_x+s.width/2)+'" y="'+(s.pos_y+s.height/2)
          +'" text-anchor="middle" dominant-baseline="central" fill="'+col.s
          +'" font-size="'+fs+'" font-weight="800" font-family="system-ui,sans-serif">'+pn+'</text>');
      }
    });
    if(frameUrl)p.push('<image href="'+frameUrl+'" x="0" y="0" width="'+cw+'" height="'+ch+'" preserveAspectRatio="none"/>');
    return '<svg viewBox="0 0 '+cw+' '+ch+'" preserveAspectRatio="xMidYMid meet" '
      +'xmlns="http://www.w3.org/2000/svg" style="width:100%;height:100%;display:block;">'+p.join('')+'</svg>';
  }

  function _buildCard(opt,actionType,onSelect){
    var btn=document.createElement('button');
    btn.style.cssText='background:rgba(255,255,255,0.05);border:2px solid rgba(255,255,255,0.12);'
      +'border-radius:18px;padding:16px 12px 12px;cursor:pointer;color:#fff;'
      +'display:flex;flex-direction:column;align-items:center;gap:8px;'
      +'transition:border-color 0.15s,background 0.15s,box-shadow 0.15s;min-width:0;';
    var thumb=document.createElement('div');
    thumb.style.cssText='width:100%;aspect-ratio:4/3;border-radius:10px;background:rgba(0,0,0,0.4);'
      +'position:relative;overflow:hidden;';
    var _hasLayout=(actionType==='collage'||actionType==='multiangle');
    var svgHtml=_hasLayout&&opt.slots&&opt.slots.length
      ?_makeSvg(opt.slots,opt.canvas_width||1920,opt.canvas_height||1080):null;
    if(svgHtml){thumb.innerHTML=svgHtml;}
    else{
      var ic=document.createElement('div');
      ic.style.cssText='position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:34px;';
      ic.textContent=actionType==='multiangle'?'\\uD83D\\uDCF8\\uD83D\\uDCF7':(actionType==='collage'?'\\uD83D\\uDDBC\\uFE0F':'\\uD83D\\uDCF7');
      thumb.appendChild(ic);
    }
    if(opt.frame_url){
      var fi=document.createElement('img');
      fi.src=opt.frame_url;
      fi.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;';
      fi.onerror=function(){fi.style.display='none';};
      thumb.appendChild(fi);
    }
    btn.appendChild(thumb);
    var nm=document.createElement('div');
    nm.style.cssText='font-size:13px;font-weight:700;text-align:center;line-height:1.3;';
    nm.textContent=opt.name||('Option '+(opt.index+1));
    btn.appendChild(nm);
    if(opt.num_captures>1){
      var cp=document.createElement('div');
      cp.style.cssText='font-size:11px;color:rgba(255,255,255,0.45);margin-top:-2px;';
      cp.textContent=opt.num_captures+' foto';
      btn.appendChild(cp);
    }
    btn.addEventListener('mouseover',function(){
      btn.style.borderColor='rgba(124,58,237,0.7)';
      btn.style.background='rgba(124,58,237,0.12)';
      btn.style.boxShadow='0 4px 24px rgba(124,58,237,0.25)';
    });
    btn.addEventListener('mouseout',function(){
      btn.style.borderColor='rgba(255,255,255,0.12)';
      btn.style.background='rgba(255,255,255,0.05)';
      btn.style.boxShadow='';
    });
    btn.addEventListener('click',function(){onSelect(opt,actionType);});
    return btn;
  }

  // Build two-column picker UI: left = scrollable grid, right = large preview + confirm
  // sections = [{label, type, opts}], onConfirm(opt, actionType)
  function _renderPickerLayout(sections,onConfirm){
    var ov=document.createElement('div');
    ov.id='__pb_layout_picker__';
    ov.style.cssText='position:fixed;top:0;left:0;width:100%;height:100%;z-index:2147483640;'
      +'background:#0d0d1a;display:flex;font-family:sans-serif;box-sizing:border-box;overflow:hidden;';

    function _close(){if(ov.parentNode)ov.parentNode.removeChild(ov);_modalOpen=false;}

    // ── LEFT PANEL ──────────────────────────────────────────────
    var left=document.createElement('div');
    left.style.cssText='width:38%;min-width:220px;background:#111126;display:flex;flex-direction:column;'
      +'border-right:1px solid rgba(255,255,255,0.08);';

    var leftHead=document.createElement('div');
    leftHead.style.cssText='padding:14px 20px 14px;border-bottom:1px solid rgba(255,255,255,0.06);flex-shrink:0;';
    var btnBack=document.createElement('button');
    btnBack.style.cssText='background:none;border:none;padding:0;cursor:pointer;display:flex;align-items:center;'
      +'gap:7px;color:rgba(255,255,255,0.5);font-size:13px;font-weight:600;margin-bottom:10px;'
      +'transition:color 0.15s;';
    btnBack.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
      +'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>'
      +'Kembali';
    btnBack.addEventListener('mouseover',function(){btnBack.style.color='#fff';});
    btnBack.addEventListener('mouseout',function(){btnBack.style.color='rgba(255,255,255,0.5)';});
    btnBack.addEventListener('click',_close);
    var leftTitle=document.createElement('div');
    leftTitle.style.cssText='color:#fff;font-size:18px;font-weight:800;letter-spacing:-0.3px;';
    leftTitle.textContent='Pilih Layout';
    var leftSub=document.createElement('div');
    leftSub.style.cssText='color:rgba(255,255,255,0.4);font-size:12px;margin-top:3px;';
    leftSub.textContent='Klik untuk preview, lanjutkan untuk mulai';
    leftHead.appendChild(btnBack);leftHead.appendChild(leftTitle);leftHead.appendChild(leftSub);
    left.appendChild(leftHead);

    var scroll=document.createElement('div');
    scroll.style.cssText='flex:1;overflow-y:auto;padding:14px 14px 20px;';

    // Collect unique group names across all sections
    var allGroups=[];
    sections.forEach(function(sec){
      (sec.opts||[]).forEach(function(opt){
        var g=(opt.group||'').trim();
        if(g&&allGroups.indexOf(g)<0)allGroups.push(g);
      });
    });
    // Build filter chip bar (only when at least one group is defined)
    var filterBar=null;
    var _activeGroup='__all__';
    if(allGroups.length>0){
      filterBar=document.createElement('div');
      filterBar.style.cssText='padding:8px 14px 0;display:flex;gap:6px;overflow-x:auto;flex-shrink:0;'
        +'scrollbar-width:none;-ms-overflow-style:none;';
      var _chips=[];
      function _makeChip(label,groupVal){
        var ch=document.createElement('button');
        ch.dataset.groupFilter=groupVal;
        ch.textContent=label;
        ch.style.cssText='flex-shrink:0;border-radius:100px;padding:5px 14px;font-size:12px;font-weight:700;'
          +'cursor:pointer;transition:background 0.15s,color 0.15s,border-color 0.15s;white-space:nowrap;';
        if(groupVal==='__all__'){ch.style.background='linear-gradient(135deg,#7c3aed,#2563eb)';ch.style.color='#fff';ch.style.border='none';}
        else{ch.style.background='rgba(255,255,255,0.06)';ch.style.color='rgba(255,255,255,0.6)';ch.style.border='1px solid rgba(255,255,255,0.15)';}
        ch.addEventListener('click',function(){
          _activeGroup=groupVal;
          _chips.forEach(function(c){
            if(c.dataset.groupFilter===groupVal){c.style.background='linear-gradient(135deg,#7c3aed,#2563eb)';c.style.color='#fff';c.style.border='none';}
            else{c.style.background='rgba(255,255,255,0.06)';c.style.color='rgba(255,255,255,0.6)';c.style.border='1px solid rgba(255,255,255,0.15)';}
          });
          _applyGroupFilter(groupVal);
        });
        return ch;
      }
      var allChip=_makeChip('Semua','__all__');
      _chips.push(allChip);filterBar.appendChild(allChip);
      allGroups.forEach(function(g){var gc=_makeChip(g,g);_chips.push(gc);filterBar.appendChild(gc);});
    }
    function _applyGroupFilter(group){
      scroll.querySelectorAll('.__pb_sec_wrap__').forEach(function(wrap){
        var cards=wrap.querySelectorAll('.__pb_card__');
        var anyVisible=false;
        cards.forEach(function(c){
          var cg=(c.dataset.group||'').trim();
          var show=(group==='__all__')||(cg===group);
          c.style.display=show?'':'none';
          if(show)anyVisible=true;
        });
        wrap.style.display=anyVisible?'':'none';
      });
    }

    var selectedOpt=null,selectedType=null;

    // ── RIGHT PANEL ─────────────────────────────────────────────
    var right=document.createElement('div');
    right.style.cssText='flex:1;display:flex;flex-direction:column;background:#0d0d1a;';

    var rightHead=document.createElement('div');
    rightHead.style.cssText='padding:14px 20px;display:flex;align-items:center;justify-content:space-between;'
      +'border-bottom:1px solid rgba(255,255,255,0.06);flex-shrink:0;';
    var rightLabel=document.createElement('div');
    rightLabel.id='__pb_sel_label__';
    rightLabel.style.cssText='color:rgba(255,255,255,0.4);font-size:13px;';
    rightLabel.textContent='Belum ada yang dipilih';
    var btnCancel=document.createElement('button');
    btnCancel.textContent='Batal';
    btnCancel.style.cssText='background:none;border:1px solid rgba(255,255,255,0.15);color:rgba(255,255,255,0.45);'
      +'padding:7px 16px;border-radius:10px;font-size:13px;cursor:pointer;';
    btnCancel.addEventListener('click',_close);
    rightHead.appendChild(rightLabel);rightHead.appendChild(btnCancel);
    right.appendChild(rightHead);

    var preview=document.createElement('div');
    preview.style.cssText='flex:1;display:flex;align-items:center;justify-content:center;padding:28px;overflow:hidden;';

    var previewInner=document.createElement('div');
    previewInner.id='__pb_preview__';
    previewInner.style.cssText='width:100%;height:100%;display:flex;align-items:center;justify-content:center;'
      +'border-radius:16px;background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.07);overflow:hidden;';

    var placeholderWrap=document.createElement('div');
    placeholderWrap.id='__pb_ph__';
    placeholderWrap.style.cssText='text-align:center;color:rgba(255,255,255,0.2);';
    placeholderWrap.innerHTML='<div style="font-size:48px;margin-bottom:12px">\\uD83D\\uDDBC\\uFE0F</div>'
      +'<div style="font-size:14px;font-weight:600;">No frame selected</div>'
      +'<div style="font-size:12px;margin-top:4px;">Frame preview will appear here</div>';
    previewInner.appendChild(placeholderWrap);
    preview.appendChild(previewInner);
    right.appendChild(preview);

    var rightFoot=document.createElement('div');
    rightFoot.style.cssText='padding:20px;display:flex;align-items:center;justify-content:center;'
      +'border-top:1px solid rgba(255,255,255,0.06);flex-shrink:0;';
    var btnOk=document.createElement('button');
    btnOk.id='__pb_btn_ok__';
    btnOk.textContent='Lanjutkan \u203a';
    btnOk.disabled=true;
    btnOk.style.cssText='background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;border:none;'
      +'border-radius:12px;padding:13px 40px;font-size:16px;font-weight:700;cursor:default;'
      +'opacity:0.4;transition:opacity 0.15s,transform 0.1s;letter-spacing:0.2px;min-width:200px;';
    btnOk.addEventListener('click',function(){
      if(selectedOpt){
        var _opt=selectedOpt,_type=selectedType;
        _close();
        if(document.querySelector('[data-pb-hand-preview]'))return;
        // Show "ready to shoot" overlay with live camera background
        var startOv=document.createElement('div');
        startOv.style.cssText='position:fixed;inset:0;z-index:2147483641;overflow:hidden;';
        // Live camera feed as background — optionally routed to the slot-0 camera
        // when the picked layout assigns a specific camera to its first photo slot.
        var camBg=document.createElement('img');
        camBg.src=_startOverlayStreamUrl(_opt);
        camBg.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:cover;';
        camBg.onerror=function(){camBg.style.display='none';startOv.style.background='#000';};
        startOv.appendChild(camBg);
        // Dark vignette over camera so button is readable
        var vignette=document.createElement('div');
        vignette.style.cssText='position:absolute;inset:0;background:rgba(0,0,0,0.35);';
        startOv.appendChild(vignette);
        // Content layer
        var startContent=document.createElement('div');
        startContent.style.cssText='position:relative;z-index:1;display:flex;flex-direction:column;'
          +'align-items:center;justify-content:center;height:100%;gap:20px;';
        var readySub=document.createElement('div');
        readySub.style.cssText='font-size:18px;color:rgba(255,255,255,0.75);font-weight:600;'
          +'background:rgba(0,0,0,0.4);padding:8px 20px;border-radius:100px;';
        readySub.textContent=(_opt.name||'')+(_opt.num_captures>1?' \u00b7 '+_opt.num_captures+' foto':'');
        var btnStart=document.createElement('button');
        btnStart.textContent='Mulai Sekarang \u25B6';
        btnStart.style.cssText='background:linear-gradient(135deg,#7c3aed,#2563eb);'
          +'color:#fff;border:none;border-radius:16px;padding:20px 64px;font-size:22px;'
          +'font-weight:800;cursor:pointer;letter-spacing:0.3px;'
          +'box-shadow:0 8px 40px rgba(124,58,237,0.6);transition:opacity 0.15s,transform 0.1s;';
        btnStart.addEventListener('mouseover',function(){btnStart.style.opacity='0.9';btnStart.style.transform='scale(1.03)';});
        btnStart.addEventListener('mouseout',function(){btnStart.style.opacity='1';btnStart.style.transform='';});
        var btnBack=document.createElement('button');
        btnBack.textContent='← Kembali';
        btnBack.style.cssText='background:rgba(255,255,255,0.1);color:rgba(255,255,255,0.7);'
          +'border:1.5px solid rgba(255,255,255,0.2);border-radius:12px;padding:12px 32px;font-size:15px;'
          +'font-weight:700;cursor:pointer;letter-spacing:0.2px;'
          +'transition:background 0.15s,color 0.15s,border-color 0.15s;backdrop-filter:blur(4px);';
        btnBack.addEventListener('mouseover',function(){btnBack.style.background='rgba(255,255,255,0.2)';btnBack.style.color='#fff';btnBack.style.borderColor='rgba(255,255,255,0.4)';});
        btnBack.addEventListener('mouseout',function(){btnBack.style.background='rgba(255,255,255,0.1)';btnBack.style.color='rgba(255,255,255,0.7)';btnBack.style.borderColor='rgba(255,255,255,0.2)';});
        startContent.appendChild(readySub);
        startContent.appendChild(btnStart);
        startContent.appendChild(btnBack);
        startOv.appendChild(startContent);
        document.body.appendChild(startOv);
        var handEnabled=window._pbHandTriggerEnabled(_type);
        var stopHand=handEnabled?window._pbArmHandTrigger(camBg,startContent,fire):function(){};
        var autoTimer=setTimeout(handEnabled?close:fire,60000);
        function close(){
          clearTimeout(autoTimer);
          stopHand();
          camBg.removeAttribute('src');
          startOv.remove();
        }
        function fire(){
          if(!startOv.isConnected)return;
          close();
          onConfirm(_opt,_type);
        }
        btnStart.addEventListener('click',fire);
        btnBack.addEventListener('click',close);
      }
    });
    rightFoot.appendChild(btnOk);
    right.appendChild(rightFoot);

    // ── SELECT HANDLER ───────────────────────────────────────────
    function _select(opt,actionType,cardEl){
      selectedOpt=opt;selectedType=actionType;
      // Update label
      var lbl=document.getElementById('__pb_sel_label__');
      if(lbl)lbl.textContent=(opt.name||'Option '+(opt.index+1))
        +(opt.num_captures>1?' \u00b7 '+opt.num_captures+' foto':'');
      lbl.style.color='rgba(255,255,255,0.85)';
      // Enable button
      var ok=document.getElementById('__pb_btn_ok__');
      if(ok){ok.disabled=false;ok.style.opacity='1';ok.style.cursor='pointer';}
      // Highlight card
      scroll.querySelectorAll('.__pb_card__').forEach(function(c){
        c.style.borderColor='rgba(255,255,255,0.12)';
        c.style.background='rgba(255,255,255,0.04)';
        c.style.boxShadow='';
      });
      if(cardEl){
        cardEl.style.borderColor='#7c3aed';
        cardEl.style.background='rgba(124,58,237,0.15)';
        cardEl.style.boxShadow='0 0 0 2px rgba(124,58,237,0.4)';
      }
      // Update preview
      var pv=document.getElementById('__pb_preview__');
      if(!pv)return;
      pv.innerHTML='';
      var wrap=document.createElement('div');
      var _cw=opt.canvas_width||1920;
      var _ch=opt.canvas_height||1080;
      wrap.style.cssText='width:100%;height:100%;overflow:hidden;border-radius:12px;';
      var svgStr=_makeSvg(opt.slots,_cw,_ch,opt.bg_color,opt.frame_url);
      if(svgStr){wrap.innerHTML=svgStr;}
      else{
        wrap.style.cssText+='background:rgba(255,255,255,0.05);display:flex;align-items:center;justify-content:center;font-size:64px;';
        wrap.textContent='\\uD83D\\uDCF7';
      }
      pv.appendChild(wrap);
    }

    // ── BUILD LEFT GRID ──────────────────────────────────────────
    sections.forEach(function(sec){
      if(!sec.opts||!sec.opts.length)return;
      var secWrap=document.createElement('div');
      secWrap.className='__pb_sec_wrap__';
      var grid=document.createElement('div');
      grid.style.cssText='display:grid;grid-template-columns:repeat(2,1fr);gap:8px;';

      sec.opts.forEach(function(opt){
        var card=document.createElement('div');
        card.className='__pb_card__';
        card.dataset.group=(opt.group||'').trim();
        card.style.cssText='background:rgba(255,255,255,0.04);border:2px solid rgba(255,255,255,0.12);'
          +'border-radius:12px;padding:8px;cursor:pointer;transition:all 0.15s;overflow:hidden;';

        var thumb=document.createElement('div');
        var _cw=opt.canvas_width||(sec.type==='collage'?1920:3);
        var _ch=opt.canvas_height||(sec.type==='collage'?1080:4);
        // Square thumbnail (xMidYMid meet inside SVG letterboxes the content)
        thumb.style.cssText='width:100%;aspect-ratio:1/1;border-radius:8px;overflow:hidden;margin-bottom:6px;';

        // SVG preview — colored numbered slots, bg_color, frame overlay inside SVG
        var svgH=_makeSvg(opt.slots,_cw,_ch,opt.bg_color,opt.frame_url);
        if(svgH){thumb.innerHTML=svgH;}
        else{
          var tic=document.createElement('div');
          tic.style.cssText='width:100%;height:100%;display:flex;align-items:center;justify-content:center;'
            +'font-size:24px;background:rgba(0,0,0,0.35);';
          tic.textContent=sec.type==='collage'?'\\uD83D\\uDDBC\\uFE0F':'\\uD83D\\uDCF7';
          thumb.appendChild(tic);
        }
        card.appendChild(thumb);

        var nm=document.createElement('div');
        nm.style.cssText='font-size:11px;font-weight:700;color:#fff;text-align:center;'
          +'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;';
        nm.textContent=opt.name||('Option '+(opt.index+1));
        card.appendChild(nm);

        if(opt.num_captures>1){
          var nc=document.createElement('div');
          nc.style.cssText='font-size:10px;color:rgba(255,255,255,0.4);text-align:center;margin-top:2px;';
          nc.textContent=opt.num_captures+' foto';
          card.appendChild(nc);
        }

        card.addEventListener('mouseover',function(){
          if(selectedOpt!==opt)card.style.borderColor='rgba(124,58,237,0.5)';
        });
        card.addEventListener('mouseout',function(){
          if(selectedOpt!==opt)card.style.borderColor='rgba(255,255,255,0.12)';
        });
        card.addEventListener('click',function(){_select(opt,sec.type,card);});
        grid.appendChild(card);
      });
      secWrap.appendChild(grid);
      scroll.appendChild(secWrap);
    });

    if(filterBar)left.appendChild(filterBar);
    left.appendChild(scroll);
    ov.appendChild(left);
    ov.appendChild(right);
    document.body.appendChild(ov);

    // Auto-select first option
    var firstSec=sections.find(function(s){return s.opts&&s.opts.length>0;});
    if(firstSec){
      var firstCard=scroll.querySelector('.__pb_card__');
      _select(firstSec.opts[0],firstSec.type,firstCard);
    }
  }

  // Pure render function — shows unified modal, calls onSelect(opt, actionType) on pick
  function _renderUnifiedModal(imgOpts,colOpts,onSelect){
    var sections=[];
    if(colOpts.length>0)sections.push({label:'Kolase',type:'collage',opts:colOpts});
    _renderPickerLayout(sections,onSelect);
  }

  // Pure render function — shows collage-only modal
  function _renderCollageModal(opts,onSelect){
    _renderPickerLayout([{label:'Kolase',type:'collage',opts:opts}],onSelect);
  }

  // Pure render function — shows multiangle-only modal
  function _renderMultiAngleModal(opts,onSelect){
    _renderPickerLayout([{label:'Multi-Angle',type:'multiangle',opts:opts}],onSelect);
  }

  // Show picker then fire the appropriate action
  function _showPicker(triggerType,onFire){
    // Multi-angle has its own dedicated picker (no mixing with image/collage).
    // Always show picker — even with a single layout — so user can review the
    // camera-per-slot mapping (preview thumbnail) before committing to capture.
    if(triggerType==='multiangle'){
      _getOpts('multiangle',function(d){
        var opts=d||[];
        if(opts.length===0){onFire('multiangle',0);return;}
        if(_modalOpen)return;
        _modalOpen=true;
        _renderMultiAngleModal(opts,function(opt,actionType){onFire(actionType,opt.index);});
      });
      return;
    }
    // Superzoom: fire first config directly (single-config action, no layout picker needed).
    if(triggerType==='superzoom'){
      _getOpts('superzoom',function(d){
        var opts=d||[];
        onFire('superzoom',opts.length?opts[0].index:0);
      });
      return;
    }
    var imgOpts=null,colOpts=null;
    function fireWithoutPicker(type,idx,opt){
      if(window._pbHandTriggerEnabled(type)){
        window._pbShowStartOverlay((opt&&opt.name)||'Foto',function(){onFire(type,idx);},type,_startOverlayStreamUrl(opt));
      }else{
        onFire(type,idx);
      }
    }
    function _tryRender(){
      if(imgOpts===null||colOpts===null)return;
      // All empty → fire immediately
      if(imgOpts.length===0&&colOpts.length===0){fireWithoutPicker(triggerType,0);return;}
      // Single image option, no collage → fire immediately (nothing to choose)
      if(triggerType==='image'&&imgOpts.length<=1&&colOpts.length===0){
        fireWithoutPicker('image',imgOpts.length?imgOpts[0].index:0,imgOpts[0]);return;
      }
      // Single collage option → fire immediately
      if(triggerType==='collage'&&colOpts.length<=1&&imgOpts.length===0){
        onFire('collage',colOpts.length?colOpts[0].index:0);return;
      }
      if(_modalOpen)return;
      _modalOpen=true;
      if(triggerType==='image'){
        _renderUnifiedModal(imgOpts,colOpts,function(opt,actionType){onFire(actionType,opt.index);});
      } else {
        _renderCollageModal(colOpts,function(opt,actionType){onFire(actionType,opt.index);});
      }
    }
    _getOpts('image',function(d){imgOpts=d||[];_tryRender();});
    _getOpts('collage',function(d){colOpts=d||[];_tryRender();});
  }

  // --- XHR intercept (axios / Quasar XHR) ---
  XMLHttpRequest.prototype.open=function(method,url){
    var m=_actionRe.exec(url);
    if(method.toUpperCase()==='GET'&&m){this._pbAct=m[1];this._pbUrl=url;}
    return _xo.apply(this,arguments);
  };

  XMLHttpRequest.prototype.send=function(body){
    var self=this;
    if(self._pbAct){
      var act=self._pbAct,orig=self._pbUrl;
      delete self._pbAct;delete self._pbUrl;
      _showPicker(act,function(actionType,idx){
        if(actionType===act&&idx===0){
          // Same type, same index — reuse original XHR
          window._pbLastAction={type:actionType,idx:idx};
          _xs.call(self,body);
        } else {
          // Different type or index — fire fresh via raw XHR
          // (never abort self — it was never sent, abort triggers Axios retry)
          _fireAction(actionType,idx);
        }
      });
      return;
    }
    return _xs.apply(this,arguments);
  };

  // --- fetch intercept (Vue/Quasar native fetch) ---
  if(_of){
    window.fetch=function(input,init){
      var url=typeof input==='string'?input:(input&&input.url?input.url:'');
      var m=_actionRe.exec(url);
      var method=(init&&init.method?init.method:'GET').toUpperCase();
      if(m&&method==='GET'){
        var act=m[1];
        return new Promise(function(resolve,reject){
          _showPicker(act,function(actionType,idx){
            window._pbLastAction={type:actionType,idx:idx};
            // Use original fetch (_of) to avoid re-triggering this interceptor
            _of.call(window,'/api/actions/'+actionType+'/'+idx,init)
              .then(resolve).catch(reject);
          });
        });
      }
      return _of.apply(this,arguments);
    };
  }

  // --- EventSource proxy: suppress 'finished' SSE from Vue during retake ---
  // Save native constructor so our own SSE connection bypasses filtering
  window._NativeEventSource=window.EventSource;
  window.EventSource=function(url,init){
    var es=new window._NativeEventSource(url,init);
    var _origAEL=es.addEventListener;
    es.addEventListener=function(type,fn,opts){
      if(type==='ProcessStateinfo'){
        return _origAEL.call(es,type,function(e){
          // Suppress 'finished' from Vue while a retake is pending — this prevents the
          // original job's finished-after-abort from sending Vue home. Once user clicks
          // Lanjutkan and _pbRetaking is cleared, the new job's 'finished' flows through.
          //
          // Do NOT suppress 'present' anymore. We need Vue to navigate to itempresenter so
          // the sharing/print/QR controls are available behind our review overlay. When the
          // user clicks Lanjutkan, the review overlay is removed and the user lands directly
          // on the itempresenter (sharing page). Our higher-z-index overlay still covers
          // the itempresenter during the review step, so the visual flow is unchanged.
          if(window._pbRetaking){
            try{
              var d=JSON.parse(e.data);
              if(d.target==='finished')return;
            }catch(x){}
          }
          // Suppress 'present' for video/boomerang jobs — Vue navigates to itempresenter which crashes for video
          try{
            var dv=JSON.parse(e.data);
            if(dv.target==='present'&&dv.jobmodel&&dv.jobmodel.typ==='video')return;
          }catch(x){}
          return fn.call(this,e);
        },opts);
      }
      return _origAEL.call(es,type,fn,opts);
    };
    return es;
  };
  window.EventSource.prototype=window._NativeEventSource.prototype;
  window.EventSource.CONNECTING=window._NativeEventSource.CONNECTING;
  window.EventSource.OPEN=window._NativeEventSource.OPEN;
  window.EventSource.CLOSED=window._NativeEventSource.CLOSED;
})();
</script>"""


_TUTORIAL_SCRIPT = r"""<script>
(function(){
  // Capture frame-selector-wrapped XHR/fetch (runs after _FRAME_SELECTOR_SCRIPT)
  var _txo=XMLHttpRequest.prototype.open;
  var _txs=XMLHttpRequest.prototype.send;
  var _tof=(typeof window.fetch==='function')?window.fetch:null;

  var _tutRe=/\/api\/actions\/(\w+)\/(\d+)(\?.*)?$/;
  var _needsPicker=['image','collage','multiangle','superzoom'];
  var _tutOpen=false;
  var _tutFeatures=[];
  var _tutUi={};

  var _tutSteps={
    image:[
      {title:'Pilih Frame',text:'Pilih layout foto yang kamu inginkan dari koleksi yang tersedia.'},
      {title:'Posisikan Diri',text:'Berdiri di depan kamera dan ikuti panduan posisi pada layar.'},
      {title:'Ambil Foto',text:'Senyum dan tekan tombol untuk mengabadikan momen terbaikmu.'}
    ],
    collage:[
      {title:'Pilih Layout',text:'Pilih susunan kolase yang kamu inginkan dari berbagai pilihan.'},
      {title:'Ambil Beberapa Foto',text:'Setiap slot kolase diambil satu per satu secara otomatis.'},
      {title:'Kolase Selesai',text:'Semua foto digabungkan menjadi satu kolase indah siap unduh.'}
    ],
    multiangle:[
      {title:'Pilih Layout',text:'Pilih komposisi multi-angle: tiap slot terhubung ke kamera berbeda.'},
      {title:'Capture Per Kamera',text:'Tiap angle diambil berurutan dari kamera yang berbeda.'},
      {title:'Foto Multi-Angle Siap',text:'Semua angle digabung jadi satu komposisi siap unduh.'}
    ],
    superzoom:[
      {title:'Kamera Wide',text:'Pertama, kamera wide mengambil foto pemandangan penuh.'},
      {title:'Kamera Tele',text:'Kemudian, kamera tele mengambil close-up subjek yang sama.'},
      {title:'Super Zoom Siap',text:'Kedua foto digabung jadi video dengan efek zoom-in sinematik.'}
    ],
    animation:[
      {title:'Berekspresi Berbeda',text:'Ganti ekspresi atau pose setiap jepret agar animasi hidup.'},
      {title:'Beberapa Jepretan',text:'Beberapa foto diambil berurutan untuk membentuk animasi.'},
      {title:'GIF Siap',text:'Foto-foto digabung menjadi animasi GIF seru yang bisa dibagikan.'}
    ],
    video:[
      {title:'Siapkan Diri',text:'Berdiri di depan kamera dan bersiap untuk direkam.'},
      {title:'Rekaman Singkat',text:'Video pendek direkam otomatis, tidak perlu menekan apa pun.'},
      {title:'Boomerang Siap',text:'Video diputar maju-mundur menghasilkan efek boomerang yang seru.'}
    ],
    livemode:[
      {title:'Mode Rekam',text:'Kamera merekam video panjang selama sesi foto berlangsung.'},
      {title:'Sesi Terekam',text:'Seluruh momen foto kamu terekam sebagai kenangan video.'},
      {title:'Video Siap',text:'Video sesi tersedia di galeri untuk diunduh atau dibagikan.'}
    ]
  };
  var _defSteps=[
    {title:'Siapkan Diri',text:'Berdiri di depan kamera dan bersiap untuk berfoto.'},
    {title:'Ikuti Panduan',text:'Ikuti petunjuk di layar untuk mendapatkan hasil terbaik.'},
    {title:'Hasil Siap',text:'Foto tersedia di galeri untuk diunduh atau dicetak.'}
  ];

  // Load config once to pick up learn_media_path and action labels/icons
  try{
    fetch('/api/config').then(function(r){return r.json();}).then(function(cfg){
      if(cfg&&cfg.xendit&&cfg.xendit.features)_tutFeatures=cfg.xendit.features||[];
      if(cfg&&cfg.uisettings)_tutUi=cfg.uisettings||{};
    }).catch(function(){});
  }catch(e){}

  function _featureForAction(act){
    for(var i=0;i<_tutFeatures.length;i++){
      var f=_tutFeatures[i];
      var id=(f.id||'').toLowerCase();
      if(id===act||id.indexOf(act)!==-1)return f;
    }
    return null;
  }

  function _getTutData(act){
    var f=_featureForAction(act);
    var steps=_tutSteps[act]||_defSteps;
    var icon=({image:'📷',collage:'🗂️',animation:'🎞️',video:'🎬',flipbook:'📖',multicamera:'👁️',multiangle:'📸',livemode:'📹',superzoom:'🔭'})[act]||'📷';
    var title=({image:'Foto',collage:'Kolase',animation:'Animasi',video:'Boomerang',flipbook:'Flipbook',multicamera:'Wigglegram',multiangle:'Multi-Angle',livemode:'Live Video',superzoom:'Super Zoom'})[act]||act;
    var sub='',mediaSrc='';
    var iconKey='action_icon_'+act,labelKey='action_label_'+act,mediaKey=act+'_learn_media';
    if(_tutUi[iconKey])icon=_tutUi[iconKey];
    if(_tutUi[labelKey])title=_tutUi[labelKey];
    if(_tutUi[mediaKey])mediaSrc=_tutUi[mediaKey];
    if(f){if(f.icon)icon=f.icon;if(f.name)title=f.name;if(f.description)sub=f.description;if(f.learn_media_path)mediaSrc=f.learn_media_path;}
    return{icon:icon,title:title,sub:sub,mediaSrc:mediaSrc,steps:steps};
  }

  function _showStartOverlay(label,onFire,act,streamUrl,onCancel){
    if(document.querySelector('[data-pb-hand-preview]')){
      if(onCancel)onCancel();
      return;
    }
    var so=document.createElement('div');
    so.style.cssText='position:fixed;inset:0;z-index:2147483641;overflow:hidden;font-family:sans-serif;';
    var cam=document.createElement('img');
    cam.src=streamUrl||'/api/aquisition/stream.mjpg';
    cam.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:cover;';
    cam.onerror=function(){cam.style.display='none';so.style.background='#000';};
    so.appendChild(cam);
    var vig=document.createElement('div');
    vig.style.cssText='position:absolute;inset:0;background:rgba(0,0,0,0.45);';
    so.appendChild(vig);
    var cnt=document.createElement('div');
    cnt.style.cssText='position:relative;z-index:1;display:flex;flex-direction:column;'
      +'align-items:center;justify-content:center;height:100%;gap:20px;';
    var lbl=document.createElement('div');
    lbl.style.cssText='font-size:18px;color:rgba(255,255,255,0.75);font-weight:600;'
      +'background:rgba(0,0,0,0.4);padding:8px 20px;border-radius:100px;';
    lbl.textContent=label||'';
    var btnS=document.createElement('button');
    btnS.textContent='Mulai Sekarang ▶';
    btnS.style.cssText='background:linear-gradient(135deg,#7c3aed,#2563eb);'
      +'color:#fff;border:none;border-radius:16px;padding:20px 64px;font-size:22px;'
      +'font-weight:800;cursor:pointer;letter-spacing:0.3px;'
      +'box-shadow:0 8px 40px rgba(124,58,237,0.6);transition:opacity 0.15s,transform 0.1s;';
    btnS.addEventListener('mouseover',function(){btnS.style.opacity='0.9';btnS.style.transform='scale(1.03)';});
    btnS.addEventListener('mouseout',function(){btnS.style.opacity='1';btnS.style.transform='';});
    var btnB=document.createElement('button');
    btnB.textContent='← Kembali';
    btnB.style.cssText='background:rgba(255,255,255,0.1);color:rgba(255,255,255,0.7);'
      +'border:1.5px solid rgba(255,255,255,0.2);border-radius:12px;padding:12px 32px;font-size:15px;'
      +'font-weight:700;cursor:pointer;letter-spacing:0.2px;transition:background 0.15s,color 0.15s,border-color 0.15s;';
    btnB.addEventListener('mouseover',function(){btnB.style.background='rgba(255,255,255,0.2)';btnB.style.color='#fff';btnB.style.borderColor='rgba(255,255,255,0.4)';});
    btnB.addEventListener('mouseout',function(){btnB.style.background='rgba(255,255,255,0.1)';btnB.style.color='rgba(255,255,255,0.7)';btnB.style.borderColor='rgba(255,255,255,0.2)';});
    cnt.appendChild(lbl);cnt.appendChild(btnS);cnt.appendChild(btnB);
    so.appendChild(cnt);document.body.appendChild(so);
    var handEnabled=window._pbHandTriggerEnabled(act);
    var stopHand=handEnabled?window._pbArmHandTrigger(cam,cnt,fire):function(){};
    var autoT=setTimeout(handEnabled?cancel:fire,60000);
    function close(){
      clearTimeout(autoT);
      stopHand();
      cam.removeAttribute('src');
      so.remove();
    }
    function fire(){
      if(!so.isConnected)return;
      close();
      onFire();
    }
    function cancel(){
      close();
      if(onCancel)onCancel();
    }
    btnS.addEventListener('click',fire);
    btnB.addEventListener('click',cancel);
  }
  window._pbShowStartOverlay=_showStartOverlay;

  function _showTutorial(act,onContinue){
    if(_tutOpen||document.querySelector('[data-pb-hand-preview]'))return;
    _tutOpen=true;
    var d=_getTutData(act);

    var ov=document.createElement('div');
    ov.id='__pb_tutorial__';
    ov.style.cssText='position:fixed;inset:0;z-index:2147483639;display:flex;font-family:sans-serif;'
      +'background:linear-gradient(135deg,#0d0d1a 0%,#1a1030 50%,#0d1a2e 100%);overflow:hidden;';

    var b1=document.createElement('div');
    b1.style.cssText='position:absolute;width:500px;height:500px;border-radius:50%;background:#3b0764;'
      +'filter:blur(80px);opacity:0.25;top:-150px;left:-150px;pointer-events:none;';
    var b2=document.createElement('div');
    b2.style.cssText='position:absolute;width:400px;height:400px;border-radius:50%;background:#1e3a8a;'
      +'filter:blur(80px);opacity:0.25;bottom:-100px;right:-100px;pointer-events:none;';
    ov.appendChild(b1);ov.appendChild(b2);

    // LEFT: visual/media
    var lc=document.createElement('div');
    lc.style.cssText='width:42%;display:flex;flex-direction:column;align-items:center;justify-content:center;'
      +'padding:48px 24px 48px 48px;gap:24px;position:relative;z-index:1;';

    if(d.mediaSrc){
      var ext=(d.mediaSrc.split('.').pop()||'').toLowerCase();
      var isVid=['mp4','webm','mov','ogg'].indexOf(ext)!==-1;
      var ms=document.createElement('div');
      ms.style.cssText='width:100%;flex:1;min-height:0;border-radius:16px;overflow:hidden;'
        +'background:rgba(0,0,0,0.12);border:1.5px solid rgba(255,255,255,0.07);display:flex;align-items:stretch;';
      var me;
      if(isVid){
        me=document.createElement('video');
        me.src='/'+d.mediaSrc;me.autoplay=true;me.loop=true;me.muted=true;
        me.setAttribute('playsinline','');
        me.style.cssText='width:100%;height:100%;object-fit:contain;display:block;';
      }else{
        me=document.createElement('img');
        me.src='/'+d.mediaSrc;
        me.style.cssText='width:100%;height:100%;object-fit:contain;display:block;';
        me.onerror=function(){
          ms.style.display='none';lc.style.alignItems='center';lc.style.justifyContent='center';
          var ic=document.createElement('div');ic.style.cssText='font-size:clamp(60px,12vw,90px);opacity:0.45;';
          ic.textContent=d.icon;lc.insertBefore(ic,lc.firstChild);
        };
      }
      ms.appendChild(me);
      lc.style.alignItems='stretch';lc.style.justifyContent='flex-start';
      lc.appendChild(ms);
    }else{
      var ic=document.createElement('div');
      ic.style.cssText='font-size:clamp(60px,12vw,90px);opacity:0.45;';
      ic.textContent=d.icon;lc.appendChild(ic);
    }
    ov.appendChild(lc);

    // RIGHT: content
    var rc=document.createElement('div');
    rc.style.cssText='flex:1;display:flex;flex-direction:column;justify-content:center;'
      +'padding:48px 48px 48px 24px;position:relative;z-index:1;overflow-y:auto;';

    var ew=document.createElement('div');
    ew.style.cssText='display:inline-flex;align-items:center;gap:7px;background:rgba(124,58,237,0.12);'
      +'border:1px solid rgba(124,58,237,0.35);border-radius:100px;padding:5px 14px;font-size:12px;'
      +'font-weight:700;color:#a78bfa;letter-spacing:0.5px;margin-bottom:16px;align-self:flex-start;';
    ew.textContent='Tutorial';rc.appendChild(ew);

    var te=document.createElement('div');
    te.style.cssText='font-size:clamp(22px,4vw,34px);font-weight:800;color:#fff;'
      +'letter-spacing:-0.5px;line-height:1.15;';
    te.textContent=d.title;rc.appendChild(te);

    if(d.sub){
      var se=document.createElement('div');
      se.style.cssText='font-size:14px;color:rgba(255,255,255,0.5);margin-top:8px;margin-bottom:24px;line-height:1.5;';
      se.textContent=d.sub;rc.appendChild(se);
    }else{te.style.marginBottom='24px';}

    var sw=document.createElement('div');
    sw.style.cssText='display:flex;flex-direction:column;gap:10px;margin-bottom:28px;';
    d.steps.forEach(function(s,i){
      var st=document.createElement('div');
      st.style.cssText='display:flex;align-items:flex-start;gap:12px;background:rgba(255,255,255,0.04);'
        +'border:1px solid rgba(255,255,255,0.08);border-radius:14px;padding:13px 15px;';
      var sn=document.createElement('div');
      sn.style.cssText='flex-shrink:0;width:28px;height:28px;background:linear-gradient(135deg,#7c3aed,#2563eb);'
        +'border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;color:#fff;margin-top:1px;';
      sn.textContent=String(i+1);
      var sb=document.createElement('div');
      var stitle=document.createElement('div');
      stitle.style.cssText='font-size:13px;font-weight:700;color:#fff;margin-bottom:2px;';
      stitle.textContent=s.title;
      var stext=document.createElement('div');
      stext.style.cssText='font-size:12px;color:rgba(255,255,255,0.5);line-height:1.45;';
      stext.textContent=s.text;
      sb.appendChild(stitle);sb.appendChild(stext);
      st.appendChild(sn);st.appendChild(sb);sw.appendChild(st);
    });
    rc.appendChild(sw);

    var br=document.createElement('div');
    br.style.cssText='display:flex;flex-direction:column;gap:10px;';

    var bc=document.createElement('button');
    bc.textContent=(_needsPicker.indexOf(act)!==-1)?'Pilih Layout →':'Mulai →';
    bc.style.cssText='background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;border:none;'
      +'border-radius:14px;padding:15px;font-size:15px;font-weight:800;cursor:pointer;'
      +'letter-spacing:0.2px;box-shadow:0 6px 28px rgba(124,58,237,0.45);transition:opacity 0.15s;';
    bc.addEventListener('mouseover',function(){bc.style.opacity='0.88';});
    bc.addEventListener('mouseout',function(){bc.style.opacity='1';});
    bc.addEventListener('click',function(){
      ov.remove();_tutOpen=false;
      if(_needsPicker.indexOf(act)!==-1){onContinue();}
      else{_showStartOverlay(d.title,onContinue,act);}
    });

    var bk=document.createElement('button');
    bk.textContent='Kembali';
    bk.style.cssText='background:rgba(255,255,255,0.05);color:rgba(255,255,255,0.5);'
      +'border:1px solid rgba(255,255,255,0.1);border-radius:12px;padding:12px;'
      +'font-size:13px;font-weight:600;cursor:pointer;transition:background 0.15s,color 0.15s;';
    bk.addEventListener('mouseover',function(){bk.style.background='rgba(255,255,255,0.1)';bk.style.color='rgba(255,255,255,0.8)';});
    bk.addEventListener('mouseout',function(){bk.style.background='rgba(255,255,255,0.05)';bk.style.color='rgba(255,255,255,0.5)';});
    bk.addEventListener('click',function(){ov.remove();_tutOpen=false;});

    br.appendChild(bc);br.appendChild(bk);rc.appendChild(br);
    ov.appendChild(rc);
    document.body.appendChild(ov);
  }

  // XHR intercept — outermost layer (wraps frame selector's overrides)
  XMLHttpRequest.prototype.open=function(method,url){
    var m=_tutRe.exec(url);
    if(method.toUpperCase()==='GET'&&m){
      if(m[2]==='0')this._tutAct=m[1];
      else if(window._pbHandTriggerEnabled(m[1]))this._handAct=m[1];
    }
    return _txo.apply(this,arguments);
  };
  XMLHttpRequest.prototype.send=function(body){
    var self=this;
    if(self._handAct){
      var handAct=self._handAct;
      delete self._handAct;
      _showStartOverlay(_getTutData(handAct).title,function(){_txs.call(self,body);},handAct);
      return;
    }
    if(self._tutAct){
      var act=self._tutAct;
      delete self._tutAct;
      _showTutorial(act,function(){
        if(_needsPicker.indexOf(act)!==-1){
          // Pass to frame selector: create new XHR and call frame-selector's open+send
          var r=new XMLHttpRequest();
          _txo.call(r,'GET','/api/actions/'+act+'/0');
          _txs.call(r,null);
        }else{
          window._pbFireAction(act,0);
        }
      });
      return;
    }
    return _txs.apply(this,arguments);
  };

  // fetch intercept
  if(_tof){
    window.fetch=function(input,init){
      var url=typeof input==='string'?input:(input&&input.url?input.url:'');
      var m=_tutRe.exec(url);
      var method=(init&&init.method?init.method:'GET').toUpperCase();
      if(m&&method==='GET'&&m[2]!=='0'&&window._pbHandTriggerEnabled(m[1])){
        return new Promise(function(resolve,reject){
          _showStartOverlay(_getTutData(m[1]).title,function(){
            _tof.call(window,input,init).then(resolve,reject);
          },m[1],undefined,function(){reject(new DOMException('Capture cancelled','AbortError'));});
        });
      }
      if(m&&method==='GET'&&m[2]==='0'){
        var act=m[1];
        return new Promise(function(resolve,reject){
          _showTutorial(act,function(){
            if(_needsPicker.indexOf(act)!==-1){
              _tof.call(window,'/api/actions/'+act+'/0',init).then(resolve).catch(reject);
            }else{
              window._pbFireAction(act,0);
              resolve(new Response('{}',{status:200}));
            }
          });
        });
      }
      return _tof.apply(this,arguments);
    };
  }
})();
</script>"""


def _make_event_mode_script(delay_seconds: int, idle_timeout: int = 0) -> str:
    return f"""<script>
(function(){{
  var _evDelay={delay_seconds};
  var _evTimer=null;
  var _evOverlay=null;
  var _evRemaining=_evDelay;

  function _qrOpen(){{return !!document.getElementById('__pb_qr_overlay__');}}

  function _showReturnOverlay(){{
    if(_evOverlay)return;
    _evRemaining=_evDelay;
    var ov=document.createElement('div');
    ov.id='__pb_event_return__';
    ov.style.cssText='position:fixed;bottom:24px;left:50%;transform:translateX(-50%);z-index:2147483646;'
      +'background:rgba(0,0,0,0.82);backdrop-filter:blur(12px);border:1px solid rgba(255,255,255,0.15);'
      +'border-radius:20px;padding:16px 28px;color:#fff;font-family:sans-serif;font-size:15px;font-weight:600;'
      +'text-align:center;box-shadow:0 8px 32px rgba(0,0,0,0.5);min-width:280px;';
    var msg=document.createElement('div');
    msg.id='__pb_event_msg__';
    msg.textContent='Kembali ke menu dalam {delay_seconds} detik...';
    var bar=document.createElement('div');
    bar.style.cssText='height:3px;background:rgba(255,255,255,0.15);border-radius:2px;margin-top:10px;overflow:hidden;';
    var prog=document.createElement('div');
    prog.id='__pb_event_prog__';
    prog.style.cssText='height:100%;background:linear-gradient(90deg,#7c3aed,#2563eb);border-radius:2px;width:100%;transition:width 0.9s linear;';
    bar.appendChild(prog);
    ov.appendChild(msg);
    ov.appendChild(bar);
    document.body.appendChild(ov);
    _evOverlay=ov;

    _evTimer=setInterval(function(){{
      // Pause while QR overlay is visible — let user scan in peace
      if(_qrOpen())return;
      _evRemaining--;
      var msgEl=document.getElementById('__pb_event_msg__');
      if(msgEl)msgEl.textContent='Kembali ke menu dalam '+_evRemaining+' detik...';
      var progEl=document.getElementById('__pb_event_prog__');
      if(progEl)progEl.style.width=Math.max(0,(_evRemaining/_evDelay*100))+'%';
      if(_evRemaining<=0){{
        clearInterval(_evTimer);_evTimer=null;
        window.location.replace('/');
      }}
    }},1000);
  }}

  // Connect to SSE and watch for processing completed
  var _es=null;
  function _connectSse(){{
    try{{
      _es=new EventSource('/api/sse');
      _es.addEventListener('ProcessStateinfo',function(e){{
        try{{
          var d=JSON.parse(e.data);
          if(d&&d.target==='completed'){{
            _showReturnOverlay();
          }}
        }}catch(ex){{}}
      }});
      _es.onerror=function(){{
        // reconnect after 3s on error
        _es.close();
        setTimeout(_connectSse,3000);
      }};
    }}catch(ex){{}}
  }}
  _connectSse();

  // Idle reset — return to menu after inactivity
  var _idleTimeout={idle_timeout};
  if(_idleTimeout>0){{
    var _idleTimer=null;
    var _idleWarn=null;
    var _idleWarnSec=10; // warn 10s before redirect

    function _resetIdle(){{
      // Don't reset if post-capture return overlay is already showing
      if(_evOverlay||_qrOpen())return;
      clearTimeout(_idleTimer);
      if(_idleWarn){{_idleWarn.remove();_idleWarn=null;}}
      _idleTimer=setTimeout(_showIdleWarn,(_idleTimeout-_idleWarnSec)*1000);
    }}

    function _showIdleWarn(){{
      if(_evOverlay||_qrOpen()){{_resetIdle();return;}}
      if(_idleWarn)return;
      var w=document.createElement('div');
      w.id='__pb_idle_warn__';
      w.style.cssText='position:fixed;top:0;left:0;width:100%;height:100%;z-index:2147483645;'
        +'background:rgba(0,0,0,0.72);display:flex;align-items:center;justify-content:center;'
        +'font-family:sans-serif;cursor:pointer;';
      var box=document.createElement('div');
      box.style.cssText='background:rgba(20,20,30,0.95);border:1px solid rgba(255,255,255,0.15);'
        +'border-radius:24px;padding:36px 44px;text-align:center;color:#fff;max-width:360px;'
        +'box-shadow:0 20px 60px rgba(0,0,0,0.6);';
      var icon=document.createElement('div');
      icon.style.cssText='font-size:48px;margin-bottom:16px;';
      icon.textContent='\\u23F3';
      var title=document.createElement('div');
      title.style.cssText='font-size:20px;font-weight:800;margin-bottom:8px;';
      title.textContent='Masih di sini?';
      var msg=document.createElement('div');
      msg.id='__pb_idle_msg__';
      msg.style.cssText='font-size:14px;color:rgba(255,255,255,0.6);margin-bottom:20px;';
      msg.textContent='Kembali ke menu dalam '+_idleWarnSec+' detik...';
      var btn=document.createElement('button');
      btn.textContent='Ya, lanjutkan';
      btn.style.cssText='background:linear-gradient(135deg,#7c3aed,#2563eb);border:none;color:#fff;'
        +'padding:12px 28px;border-radius:12px;font-size:15px;font-weight:700;cursor:pointer;';
      btn.addEventListener('click',function(e){{e.stopPropagation();_resetIdle();}});
      box.appendChild(icon);box.appendChild(title);box.appendChild(msg);box.appendChild(btn);
      w.appendChild(box);
      w.addEventListener('click',function(){{_resetIdle();}});
      document.body.appendChild(w);
      _idleWarn=w;

      var _warnRemaining=_idleWarnSec;
      var _warnTimer=setInterval(function(){{
        _warnRemaining--;
        var el=document.getElementById('__pb_idle_msg__');
        if(el)el.textContent='Kembali ke menu dalam '+_warnRemaining+' detik...';
        if(_warnRemaining<=0){{
          clearInterval(_warnTimer);
          window.location.replace('/');
        }}
      }},1000);
    }}

    ['click','touchstart','keydown','mousemove'].forEach(function(ev){{
      document.addEventListener(ev,_resetIdle,{{passive:true}});
    }});
    _resetIdle();
  }}
}})();
</script>"""


_QR_BUTTON_SCRIPT = """<script>
(function(){
  var _overlay=null;
  function _openQr(id){
    if(_overlay){_overlay.remove();_overlay=null;}
    var ov=document.createElement('div');
    ov.id='__pb_qr_overlay__';
    ov.style.cssText='position:fixed;top:0;left:0;width:100%;height:100%;z-index:2147483647;background:rgba(0,0,0,0.75);display:flex;align-items:center;justify-content:center;';
    var fr=document.createElement('iframe');
    fr.src='/qr?id='+id;
    fr.style.cssText='width:440px;height:640px;border:none;border-radius:24px;box-shadow:0 20px 60px rgba(0,0,0,0.6);';
    ov.appendChild(fr);
    ov.addEventListener('click',function(e){if(e.target===ov){ov.remove();_overlay=null;}});
    document.body.appendChild(ov);
    _overlay=ov;
  }
  window.addEventListener('message',function(e){
    if(e.data==='pb-qr-close'&&_overlay){_overlay.remove();_overlay=null;}
  });

  // Path 1: XHR intercept (axios) — runs inside user gesture window, popup allowed
  try{
    var _xo=XMLHttpRequest.prototype.open,_xs=XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open=function(m,u){this._pu=u;this._pm=m;return _xo.apply(this,arguments);};
    XMLHttpRequest.prototype.send=function(){
      if(this._pm&&this._pm.toUpperCase()==='POST'&&this._pu&&this._pu.indexOf('/api/share/actions/')!==-1){
        var self=this;
        self.addEventListener('load',function(){
          try{var b=JSON.parse(self.responseText);if(b&&b.qr_trigger&&b.mediaitem_id)_openQr(b.mediaitem_id);}catch(e){}
        });
      }
      return _xs.apply(this,arguments);
    };
  }catch(e){}

  // Path 2: fetch intercept (native fetch SPA) — same idea
  try{
    var _of=window.fetch;
    window.fetch=function(u,o){
      var p=_of.apply(this,arguments);
      if(typeof u==='string'&&u.indexOf('/api/share/actions/')!==-1){
        p.then(function(r){return r.ok?r.clone().json():null;}).then(function(b){
          if(b&&b.qr_trigger&&b.mediaitem_id)_openQr(b.mediaitem_id);
        }).catch(function(){});
      }
      return p;
    };
  }catch(e){}

  // Path 3: polling fallback — catches upload-complete auto-trigger
  var _lt=0,_rd=false;
  function _poll(){
    fetch('/api/r2/pending-qr').then(function(r){return r.json();}).then(function(d){
      var ts=(d&&d.triggered_at)||0;
      if(!_rd){_lt=ts;_rd=true;}
      else if(d&&d.mediaitem_id&&ts>_lt){_lt=ts;_openQr(d.mediaitem_id);}
    }).catch(function(){if(!_rd)_rd=true;});
    setTimeout(_poll,2000);
  }
  _poll();
})();
</script>"""


_RESULT_THUMBS_SCRIPT = """<script>
(function(){
  var _strip=null;
  var _liveLoadingWrap=null;  // spinner placeholder while livemode video renders
  var _retakeAction=null;     // set when user clicks Retake — kept set until new job counting starts

  // ── Approval auto-skip countdown bar (shown during approval state) ──
  var _progEl=null,_progFill=null,_progLabel=null,_progDot=null;
  var _approvT=null;       // setInterval handle
  var _approvStartMs=0;    // wall-clock start
  var _approvDurMs=0;      // total timeout in ms

  function _ensureProgEl(){
    if(_progEl)return;
    if(!document.getElementById('_pb_prog_style')){
      var st=document.createElement('style');
      st.id='_pb_prog_style';
      st.textContent='@keyframes _pb_fadein{from{opacity:0;transform:translateY(-6px)}to{opacity:1;transform:translateY(0)}}';
      document.head.appendChild(st);
    }
    var wrap=document.createElement('div');
    wrap.id='_pb_prog_wrap';
    wrap.style.cssText='position:fixed;top:0;left:0;right:0;z-index:2147483647;'
      +'display:none;flex-direction:column;align-items:center;pointer-events:none;'
      +'animation:_pb_fadein 0.2s ease;';
    // Slim top bar that depletes
    var track=document.createElement('div');
    track.style.cssText='width:100%;height:4px;background:rgba(255,255,255,0.08);overflow:hidden;';
    _progFill=document.createElement('div');
    _progFill.style.cssText='height:100%;width:100%;background:#22c55e;'
      +'transition:width 0.1s linear,background-color 0.4s ease;';
    track.appendChild(_progFill);
    wrap.appendChild(track);
    // Status badge with countdown text
    var badge=document.createElement('div');
    badge.style.cssText='margin-top:8px;display:flex;align-items:center;gap:8px;'
      +'background:rgba(13,13,26,0.92);backdrop-filter:blur(8px);'
      +'border:1px solid rgba(34,197,94,0.4);border-radius:100px;'
      +'padding:6px 16px 6px 12px;font-family:sans-serif;font-size:13px;font-weight:700;color:#fff;'
      +'box-shadow:0 4px 20px rgba(0,0,0,0.5);';
    _progDot=document.createElement('div');
    _progDot.style.cssText='width:8px;height:8px;border-radius:50%;background:#22c55e;flex-shrink:0;'
      +'animation:_lm_pulse 1s ease-in-out infinite;transition:background-color 0.4s ease;';
    _progLabel=document.createElement('span');
    badge.appendChild(_progDot);badge.appendChild(_progLabel);
    wrap.appendChild(badge);
    document.body.appendChild(wrap);
    _progEl=wrap;
  }

  function _stopApprovalCountdown(){
    if(_approvT){clearInterval(_approvT);_approvT=null;}
    if(_progEl)_progEl.style.display='none';
  }

  function _startApprovalCountdown(seconds){
    _ensureProgEl();
    _stopApprovalCountdown();
    _approvDurMs=Math.max(500,seconds*1000);
    _approvStartMs=Date.now();
    _progEl.style.display='flex';
    _progFill.style.width='100%';
    _progFill.style.background='#22c55e';
    _progDot.style.background='#22c55e';
    _progLabel.textContent='Auto-lanjut dalam '+seconds.toFixed(1)+' detik';
    _approvT=setInterval(function(){
      var elapsed=Date.now()-_approvStartMs;
      var remaining=Math.max(0,_approvDurMs-elapsed);
      var pct=(remaining/_approvDurMs)*100;
      _progFill.style.width=pct+'%';
      var color=pct>50?'#22c55e':(pct>20?'#eab308':'#ef4444');
      _progFill.style.background=color;
      _progDot.style.background=color;
      _progLabel.textContent='Auto-lanjut dalam '+(remaining/1000).toFixed(1)+' detik';
      if(remaining<=0){
        clearInterval(_approvT);_approvT=null;
        _progLabel.textContent='Lanjut...';
      }
    },80);
  }

  // Inject spinner keyframes once
  (function(){
    if(document.getElementById('_lm_spin_style'))return;
    var s=document.createElement('style');
    s.id='_lm_spin_style';
    s.textContent='@keyframes _lm_spin{to{transform:rotate(360deg)}}';
    document.head.appendChild(s);
  })();

  function _addLiveLoadingPlaceholder(){
    if(!_strip||_liveLoadingWrap)return;
    var wrap=document.createElement('div');
    wrap.style.cssText='width:72px;height:72px;border-radius:10px;'
      +'border:2px solid rgba(124,58,237,0.6);position:relative;'
      +'background:#111;box-shadow:0 4px 16px rgba(0,0,0,0.5);flex-shrink:0;'
      +'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;';
    var spin=document.createElement('div');
    spin.style.cssText='width:26px;height:26px;border-radius:50%;'
      +'border:3px solid rgba(124,58,237,0.25);border-top-color:#7c3aed;'
      +'animation:_lm_spin 0.75s linear infinite;';
    var lbl=document.createElement('div');
    lbl.textContent='VIDEO';
    lbl.style.cssText='font-size:8px;color:rgba(255,255,255,0.45);font-family:sans-serif;letter-spacing:0.5px;';
    wrap.appendChild(spin);
    wrap.appendChild(lbl);
    _strip.appendChild(wrap);
    _liveLoadingWrap=wrap;
  }

  function _replaceLiveLoading(items){
    if(_liveLoadingWrap){_liveLoadingWrap.remove();_liveLoadingWrap=null;}
    _appendToStrip(items);
  }

  // ── Print layout preview (shown during countdown / capture) ──────
  var _printPrev=null;
  var _printPrevSlots=[];  // array of slot container divs for per-capture updates

  // Inject pulse keyframe once (shared with spinner)
  (function(){
    if(document.getElementById('_lm_pulse_style'))return;
    var s=document.createElement('style');
    s.id='_lm_pulse_style';
    s.textContent='@keyframes _lm_pulse{0%,100%{opacity:1}50%{opacity:0.35}}';
    document.head.appendChild(s);
  })();

  function _toUrl(f){
    if(!f)return null;
    var s=String(f).replace(/\\\\/g,'/');
    if(s.startsWith('userdata/'))s=s.slice(9);
    return'/userdata/'+s;
  }

  // Update slot contents.
  // slotItemIds: per-slot array — UUID string = kept photo, null = slot to capture.
  // captureUuids: UUIDs of captures taken so far in this job (in capture order).
  function _updatePrintPreviewSlot(captureUuids,slotItemIds){
    var captureOrder=0; // tracks index into captureUuids for non-kept slots
    _printPrevSlots.forEach(function(slotDiv,idx){
      while(slotDiv.firstChild)slotDiv.removeChild(slotDiv.firstChild);
      slotDiv.style.background='';
      var keptId=slotItemIds&&slotItemIds[idx];
      if(keptId){
        // Kept slot from retake: show thumbnail via media router
        var kp=document.createElement('img');
        kp.src='/media/thumbnail/'+keptId;
        kp.style.cssText='width:100%;height:100%;object-fit:cover;display:block;';
        kp.onerror=function(){kp.style.display='none';slotDiv.style.background='rgba(255,255,255,0.10)';};
        slotDiv.appendChild(kp);
      }else{
        // Capture slot — determine state from captureUuids
        var order=captureOrder++;
        if(captureUuids&&order<captureUuids.length){
          // Already captured: show approval preview
          var ap=document.createElement('img');
          ap.src='/api/processing/approval/'+captureUuids[order];
          ap.style.cssText='width:100%;height:100%;object-fit:cover;display:block;';
          ap.onerror=function(){ap.style.display='none';slotDiv.style.background='rgba(255,255,255,0.10)';};
          slotDiv.appendChild(ap);
        }else if(!captureUuids||order===captureUuids.length){
          // Current slot: live camera
          var cam=document.createElement('img');
          cam.src='/api/aquisition/stream.mjpg';
          cam.style.cssText='width:100%;height:100%;object-fit:cover;display:block;';
          cam.onerror=function(){cam.style.display='none';};
          slotDiv.appendChild(cam);
        }else{
          // Future slot: dark
          slotDiv.style.background='rgba(0,0,0,0.50)';
        }
      }
    });
  }

  function _showPrintPreview(jobmodel){
    if(!jobmodel)return;
    var typ=jobmodel.typ;
    if(typ!=='image'&&typ!=='collage')return;
    var cfg=jobmodel.configuration_set&&jobmodel.configuration_set.processing;
    if(!cfg)return;

    var captureUuids=jobmodel.capture_uuids||[];
    var slotItemIds=jobmodel.slot_item_ids||[];
    var isRetake=slotItemIds.length>0;

    // If already visible with slots, just update which slot is live
    if(_printPrev&&_printPrevSlots.length>0){
      _updatePrintPreviewSlot(captureUuids,slotItemIds);
      return;
    }
    // If already visible without slots (single image), nothing to update
    if(_printPrev)return;

    var cw,ch,slots,frameUrl,bgColor,bgImgUrl;
    if(typ==='collage'){
      cw=cfg.canvas_width||1800; ch=cfg.canvas_height||1200;
      frameUrl=cfg.canvas_img_front_enable?_toUrl(cfg.canvas_img_front_file):null;
      bgColor=cfg.canvas_fill_background_enable?cfg.canvas_fill_background_color:null;
      bgImgUrl=cfg.canvas_img_background_enable?_toUrl(cfg.canvas_img_background_file):null;
      if(isRetake){
        // Retake: include ALL photo slots so kept slots are visible
        slots=(cfg.merge_definition||[]).filter(function(s){return s.slot_type!=='qr';});
      }else{
        slots=(cfg.merge_definition||[]).filter(function(s){return!s.predefined_image&&s.slot_type!=='qr';});
      }
    } else {
      cw=1920;ch=1280;
      frameUrl=cfg.img_frame_enable?_toUrl(cfg.img_frame_file):null;
      bgColor=null;bgImgUrl=null;slots=[];
    }

    // Scale to fit in max 300px tall, capped at 380px wide
    var maxH=Math.round(Math.min(300,window.innerHeight*0.42));
    var scale=maxH/ch;
    var pw=Math.round(cw*scale);
    var ph=maxH;
    if(pw>380){scale=380/cw;pw=380;ph=Math.round(ch*scale);}

    var wrap=document.createElement('div');
    wrap.style.cssText='position:fixed;right:16px;top:50%;transform:translateY(-50%);'
      +'z-index:2147483638;display:flex;flex-direction:column;align-items:flex-end;gap:5px;'
      +'pointer-events:none;';

    var lbl=document.createElement('div');
    lbl.style.cssText='font-size:9px;color:rgba(255,255,255,0.38);font-family:sans-serif;letter-spacing:1px;';
    lbl.textContent='PRINT PREVIEW';
    wrap.appendChild(lbl);

    var canvas=document.createElement('div');
    canvas.style.cssText='position:relative;width:'+pw+'px;height:'+ph+'px;'
      +'border-radius:6px;overflow:hidden;background:#1a1a1a;'
      +'box-shadow:0 6px 32px rgba(0,0,0,0.7),0 0 0 1px rgba(255,255,255,0.07);';

    // Background colour
    if(bgColor){
      var bc=typeof bgColor==='string'?bgColor:null;
      if(!bc&&typeof bgColor==='object'){
        try{bc='rgb('+Math.round(bgColor.r||0)+','+Math.round(bgColor.g||0)+','+Math.round(bgColor.b||0)+')';}catch(e){}
      }
      if(bc)canvas.style.background=bc;
    }

    // Background image
    if(bgImgUrl){
      var bi=document.createElement('img');
      bi.src=bgImgUrl;
      bi.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:cover;';
      canvas.appendChild(bi);
    }

    // Slot containers (filled dynamically by _updatePrintPreviewSlot)
    _printPrevSlots=[];
    if(slots.length>0){
      slots.forEach(function(s){
        var sx=Math.round(s.pos_x*scale),sy=Math.round(s.pos_y*scale);
        var sw=Math.round(s.width*scale),sh=Math.round(s.height*scale);
        var slotDiv=document.createElement('div');
        slotDiv.style.cssText='position:absolute;overflow:hidden;box-sizing:border-box;'
          +'left:'+sx+'px;top:'+sy+'px;width:'+sw+'px;height:'+sh+'px;';
        canvas.appendChild(slotDiv);
        _printPrevSlots.push(slotDiv);
      });
    } else {
      // Single image: one full-canvas camera feed
      var ci=document.createElement('img');
      ci.src='/api/aquisition/stream.mjpg';
      ci.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block;';
      ci.onerror=function(){ci.style.display='none';};
      canvas.appendChild(ci);
    }

    // Frame PNG overlaid on top
    if(frameUrl){
      var fi=document.createElement('img');
      fi.src=frameUrl;
      fi.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:fill;';
      fi.onerror=function(){fi.style.display='none';};
      canvas.appendChild(fi);
    }

    // Live indicator badge
    var badge=document.createElement('div');
    badge.style.cssText='position:absolute;top:5px;left:5px;display:flex;align-items:center;gap:3px;'
      +'background:rgba(0,0,0,0.55);border-radius:100px;padding:2px 6px;';
    badge.innerHTML='<div style="width:5px;height:5px;border-radius:50%;background:#ef4444;'
      +'animation:_lm_pulse 1s ease-in-out infinite;"></div>'
      +'<span style="font-size:8px;color:rgba(255,255,255,0.75);font-family:sans-serif;letter-spacing:0.4px;">LIVE</span>';
    canvas.appendChild(badge);

    wrap.appendChild(canvas);
    document.body.appendChild(wrap);
    _printPrev=wrap;

    // Fill initial slot state
    if(_printPrevSlots.length>0)_updatePrintPreviewSlot(captureUuids,slotItemIds);
  }

  function _hidePrintPreview(){
    if(_printPrev){_printPrev.remove();_printPrev=null;}
    _printPrevSlots=[];
  }

  // ── Full-page review screen (shown at present state) ────────────
  function _showReview(items,jobmodel){
    if(document.getElementById('__pb_review__'))return;
    _hidePrintPreview();

    // Backend returns result_items with all phase1 images in slot order (kept + new for retake).
    // Simply filter by type='image' — order is already correct for both normal and retake jobs.
    var photoItems=items.filter(function(it){return it.type==='image';});
    if(!photoItems.length)photoItems=items.slice(0,1);

    // Extract layout config
    var cfg=jobmodel&&jobmodel.configuration_set&&jobmodel.configuration_set.processing;
    var typ=jobmodel&&jobmodel.typ;
    var cw=1920,ch=1280,slots=[],frameUrl=null,bgColor=null,bgImgUrl=null;
    if(cfg){
      // multiangle reuses CollageConfigurationSet, so it has merge_definition + canvas_* fields
      if(typ==='collage'||typ==='multiangle'){
        cw=cfg.canvas_width||1920; ch=cfg.canvas_height||1280;
        frameUrl=cfg.canvas_img_front_enable?_toUrl(cfg.canvas_img_front_file):null;
        bgColor=cfg.canvas_fill_background_enable?cfg.canvas_fill_background_color:null;
        bgImgUrl=cfg.canvas_img_background_enable?_toUrl(cfg.canvas_img_background_file):null;
        // For partial retake, kept slots have predefined_image set (path to kept photo) — must
        // still be rendered in the layout. Detect retake via slot_item_ids: when present, include
        // ALL photo slots so kept + new align with photoItems order.
        var isRetake=(jobmodel.slot_item_ids||[]).length>0;
        slots=(cfg.merge_definition||[]).filter(function(s){
          if(s.slot_type==='qr')return false;
          return isRetake?true:!s.predefined_image;
        });
      } else {
        frameUrl=cfg.img_frame_enable?_toUrl(cfg.img_frame_file):null;
      }
    }
    // Single image or fallback: one full-canvas slot
    if(!slots.length) slots=[{pos_x:0,pos_y:0,width:cw,height:ch}];

    var selIdx=0;

    // ── PAGE SHELL ──
    var page=document.createElement('div');
    page.id='__pb_review__';
    page.style.cssText='position:fixed;inset:0;z-index:2147483642;background:#0d0d0d;'
      +'display:flex;flex-direction:column;font-family:sans-serif;';

    // HEADER
    var hdr=document.createElement('div');
    hdr.style.cssText='flex-shrink:0;padding:14px 24px;display:flex;align-items:center;gap:10px;'
      +'border-bottom:1px solid rgba(255,255,255,0.07);';
    var ht=document.createElement('div');
    ht.style.cssText='color:#fff;font-size:15px;font-weight:800;letter-spacing:0.3px;';
    ht.textContent='Review Foto';
    var hs=document.createElement('div');
    hs.style.cssText='color:rgba(255,255,255,0.28);font-size:11px;';
    hs.textContent='Klik slot di layout atau gunakan \u2039 \u203a untuk navigasi foto';
    hdr.appendChild(ht);hdr.appendChild(hs);
    page.appendChild(hdr);

    // MAIN (left + right)
    var main=document.createElement('div');
    main.style.cssText='flex:1;display:flex;min-height:0;';

    // ── LEFT: print layout ──
    var leftPanel=document.createElement('div');
    leftPanel.style.cssText='flex-shrink:0;display:flex;align-items:center;justify-content:center;'
      +'padding:20px;border-right:1px solid rgba(255,255,255,0.06);';

    var canvasEl=document.createElement('div');
    canvasEl.style.cssText='position:relative;overflow:hidden;background:#1a1a1a;';

    // Background colour
    if(bgColor){
      var bc=typeof bgColor==='string'?bgColor:null;
      if(!bc&&typeof bgColor==='object'){
        try{bc='rgb('+Math.round(bgColor.r||0)+','+Math.round(bgColor.g||0)+','+Math.round(bgColor.b||0)+')';}catch(e){}
      }
      if(bc)canvasEl.style.background=bc;
    }
    if(bgImgUrl){
      var bgi=document.createElement('img');
      bgi.src=bgImgUrl;
      bgi.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:cover;';
      canvasEl.appendChild(bgi);
    }

    var slotEls=[];

    function _setActive(idx){
      selIdx=idx;
      slotEls.forEach(function(el,i){
        var active=(i===idx);
        el.style.outline=active?'3px solid #7c3aed':'2px solid rgba(255,255,255,0.18)';
        el.style.outlineOffset=active?'-3px':'-2px';
        el.style.zIndex=active?'2':'1';
      });
      // Update right panel
      var item=photoItems[idx];
      if(item)photoImg.src='/media/full/'+item.id;
      navLbl.textContent='Foto '+(idx+1)+' dari '+photoItems.length;
      btnPrev.style.opacity=idx===0?'0.25':'1';
      btnNext.style.opacity=idx===photoItems.length-1?'0.25':'1';
      btnPrev.disabled=idx===0;
      btnNext.disabled=idx===photoItems.length-1;
    }

    slots.forEach(function(slot,i){
      var se=document.createElement('div');
      se.style.cssText='position:absolute;box-sizing:border-box;cursor:pointer;overflow:hidden;'
        +'transition:outline 0.12s;';
      se._slot=slot;
      if(photoItems[i]){
        var si=document.createElement('img');
        si.src='/media/thumbnail/'+photoItems[i].id;
        si.style.cssText='width:100%;height:100%;object-fit:cover;display:block;';
        si.onerror=function(){si.style.display='none';};
        se.appendChild(si);
      }
      // Number badge
      if(photoItems.length>1){
        var nb=document.createElement('div');
        nb.style.cssText='position:absolute;top:4px;left:4px;background:rgba(0,0,0,0.65);'
          +'border-radius:100px;padding:1px 7px;font-size:10px;color:#fff;font-weight:700;z-index:3;';
        nb.textContent=i+1;
        se.appendChild(nb);
      }
      se.addEventListener('click',function(){
        if(i<photoItems.length)_setActive(i);
      });
      canvasEl.appendChild(se);
      slotEls.push(se);
    });

    // Frame overlay on top
    if(frameUrl){
      var fi=document.createElement('img');
      fi.src=frameUrl;
      fi.style.cssText='position:absolute;inset:0;width:100%;height:100%;'
        +'object-fit:fill;pointer-events:none;z-index:4;';
      fi.onerror=function(){fi.style.display='none';};
      canvasEl.appendChild(fi);
    }

    leftPanel.appendChild(canvasEl);

    // ── RIGHT: selected photo ──
    var rightPanel=document.createElement('div');
    rightPanel.style.cssText='flex:1;display:flex;flex-direction:column;'
      +'align-items:center;justify-content:center;padding:20px;gap:16px;min-width:0;';

    var photoWrap=document.createElement('div');
    photoWrap.style.cssText='flex:1;display:flex;align-items:center;justify-content:center;'
      +'width:100%;min-height:0;';
    var photoImg=document.createElement('img');
    photoImg.style.cssText='max-width:100%;max-height:100%;object-fit:contain;border-radius:8px;'
      +'box-shadow:0 8px 40px rgba(0,0,0,0.7);';
    photoWrap.appendChild(photoImg);
    rightPanel.appendChild(photoWrap);

    // Nav bar
    var nav=document.createElement('div');
    nav.style.cssText='flex-shrink:0;display:flex;align-items:center;gap:18px;';
    var _btnCss='background:rgba(255,255,255,0.07);border:1px solid rgba(255,255,255,0.12);'
      +'color:#fff;width:38px;height:38px;border-radius:50%;font-size:22px;cursor:pointer;'
      +'display:flex;align-items:center;justify-content:center;transition:background 0.12s;';
    var btnPrev=document.createElement('button');
    btnPrev.innerHTML='&#8249;';btnPrev.style.cssText=_btnCss;
    btnPrev.addEventListener('click',function(){if(selIdx>0)_setActive(selIdx-1);});
    var navLbl=document.createElement('div');
    navLbl.style.cssText='color:rgba(255,255,255,0.45);font-size:13px;min-width:90px;text-align:center;';
    var btnNext=document.createElement('button');
    btnNext.innerHTML='&#8250;';btnNext.style.cssText=_btnCss;
    btnNext.addEventListener('click',function(){if(selIdx<photoItems.length-1)_setActive(selIdx+1);});
    nav.appendChild(btnPrev);nav.appendChild(navLbl);nav.appendChild(btnNext);
    rightPanel.appendChild(nav);

    main.appendChild(leftPanel);main.appendChild(rightPanel);
    page.appendChild(main);

    // FOOTER
    var ftr=document.createElement('div');
    ftr.style.cssText='flex-shrink:0;padding:14px 24px;display:flex;justify-content:space-between;'
      +'align-items:center;border-top:1px solid rgba(255,255,255,0.07);';
    var btnR=document.createElement('button');
    btnR.innerHTML='&#8617; Retake';
    btnR.style.cssText='background:transparent;border:2px solid rgba(239,68,68,0.5);'
      +'color:#f87171;border-radius:10px;padding:10px 26px;font-size:14px;font-weight:700;'
      +'cursor:pointer;transition:background 0.15s;';
    btnR.addEventListener('mouseover',function(){btnR.style.background='rgba(239,68,68,0.08)';});
    btnR.addEventListener('mouseout',function(){btnR.style.background='transparent';});
    btnR.addEventListener('click',function(){
      page.remove();
      window._pbRetaking=true;
      var actionInfo=window._pbLastAction||{type:typ||'image',idx:0};
      if(photoItems.length>1&&(typ==='collage'||typ==='multiangle')){
        // Partial retake: only recapture the selected slot.
        // Keep _pbPartialRetaking=true through the entire retake flow so Vue stays suppressed
        // (counting/capture/completed/present) and doesn't navigate to its own live view.
        window._pbPartialRetaking=true;
        var keptIds=photoItems.map(function(item,i){return i===selIdx?null:item.id;});
        fetch('/api/processing/retake-slot',{
          method:'POST',
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({action_index:actionInfo.idx,action_type:actionInfo.type||typ||'collage',slot_index:selIdx,kept_item_ids:keptIds})
        }).catch(function(){window._pbRetaking=false;window._pbPartialRetaking=false;});
      } else {
        // Single photo: abort + restart full job
        _retakeAction=actionInfo;
        fetch('/api/processing/abort').catch(function(){window._pbRetaking=false;});
      }
    });
    var btnC=document.createElement('button');
    btnC.textContent='Lanjutkan \u2192';
    btnC.style.cssText='background:linear-gradient(135deg,#7c3aed,#2563eb);border:none;'
      +'color:#fff;border-radius:10px;padding:10px 36px;font-size:15px;font-weight:800;'
      +'cursor:pointer;box-shadow:0 4px 20px rgba(124,58,237,0.4);transition:opacity 0.15s;';
    btnC.addEventListener('mouseover',function(){btnC.style.opacity='0.88';});
    btnC.addEventListener('mouseout',function(){btnC.style.opacity='1';});
    btnC.addEventListener('click',function(){
      page.remove();_showStrip(items);
      // Release retake suppression so Vue receives 'finished' and navigates to item presenter
      window._pbRetaking=false;
      window._pbPartialRetaking=false;
      fetch('/api/processing/next').catch(function(){});
    });
    ftr.appendChild(btnR);ftr.appendChild(btnC);
    page.appendChild(ftr);
    document.body.appendChild(page);

    // ── Scale canvas to fit left panel after mount ──
    requestAnimationFrame(function(){
      var hh=hdr.offsetHeight+ftr.offsetHeight;
      var availH=window.innerHeight-hh-40;
      var availW=Math.round(window.innerWidth*0.44)-40;
      var sc=Math.min(availW/cw,availH/ch);
      var pw=Math.round(cw*sc),ph=Math.round(ch*sc);
      canvasEl.style.width=pw+'px';canvasEl.style.height=ph+'px';
      leftPanel.style.width=(pw+40)+'px';
      slotEls.forEach(function(el){
        var s=el._slot;
        el.style.left=Math.round(s.pos_x*sc)+'px';
        el.style.top=Math.round(s.pos_y*sc)+'px';
        el.style.width=Math.round(s.width*sc)+'px';
        el.style.height=Math.round(s.height*sc)+'px';
      });
      _setActive(0);
    });

    // Keyboard nav
    function _onKey(e){
      if(e.key==='ArrowLeft'&&selIdx>0)_setActive(selIdx-1);
      if(e.key==='ArrowRight'&&selIdx<photoItems.length-1)_setActive(selIdx+1);
      if(e.key==='Escape'){btnC.click();}
    }
    document.addEventListener('keydown',_onKey);
    // Cleanup listener when page is removed
    var obs=new MutationObserver(function(ml,o){
      if(!document.getElementById('__pb_review__')){
        document.removeEventListener('keydown',_onKey);o.disconnect();
      }
    });
    obs.observe(document.body,{childList:true});
  }

  // Full-screen viewer
  function _openFull(items,idx){
    var ov=document.createElement('div');
    ov.style.cssText='position:fixed;inset:0;z-index:2147483646;background:rgba(0,0,0,0.92);'
      +'display:flex;flex-direction:column;align-items:center;justify-content:center;';

    var cur=idx;

    function _render(){
      ov.innerHTML='';
      var item=items[cur];

      // Close button
      var btnClose=document.createElement('button');
      btnClose.textContent='\\u00d7';
      btnClose.style.cssText='position:absolute;top:16px;right:20px;background:none;border:none;'
        +'color:#fff;font-size:36px;cursor:pointer;line-height:1;z-index:1;';
      btnClose.addEventListener('click',function(){ov.remove();});
      ov.appendChild(btnClose);

      // Counter
      if(items.length>1){
        var ctr=document.createElement('div');
        ctr.style.cssText='position:absolute;top:20px;left:50%;transform:translateX(-50%);'
          +'color:rgba(255,255,255,0.5);font-size:13px;font-family:sans-serif;';
        ctr.textContent=(cur+1)+' / '+items.length;
        ov.appendChild(ctr);
      }

      // Media element — use video for mp4/webm, img for everything else (gif, webp, jpg, png)
      var isVideo=(item.ext==='mp4'||item.ext==='webm'||item.type==='video'||item.type==='multicamera');
      var el;
      if(isVideo){
        el=document.createElement('video');
        el.src='/media/full/'+item.id;
        el.controls=true;el.autoplay=true;el.loop=true;
        el.style.cssText='max-width:90vw;max-height:80vh;border-radius:12px;';
      } else {
        el=document.createElement('img');
        el.src='/media/full/'+item.id;
        el.style.cssText='max-width:90vw;max-height:80vh;border-radius:12px;object-fit:contain;';
      }
      ov.appendChild(el);

      // Prev / Next buttons
      if(items.length>1){
        var _navCss='position:absolute;top:50%;transform:translateY(-50%);'
          +'background:rgba(255,255,255,0.1);border:none;color:#fff;font-size:40px;'
          +'width:48px;height:48px;border-radius:50%;cursor:pointer;display:flex;align-items:center;justify-content:center;';
        var btnP=document.createElement('button');
        btnP.innerHTML='&#8249;';
        btnP.style.cssText=_navCss+'left:16px;';
        btnP.addEventListener('click',function(){cur=(cur-1+items.length)%items.length;_render();});
        var btnN=document.createElement('button');
        btnN.innerHTML='&#8250;';
        btnN.style.cssText=_navCss+'right:16px;';
        btnN.addEventListener('click',function(){cur=(cur+1)%items.length;_render();});
        ov.appendChild(btnP);ov.appendChild(btnN);
      }

      // Thumbnail row at bottom
      if(items.length>1){
        var row=document.createElement('div');
        row.style.cssText='position:absolute;bottom:16px;display:flex;gap:6px;';
        items.forEach(function(it,i){
          var dot=document.createElement('div');
          dot.style.cssText='width:8px;height:8px;border-radius:50%;cursor:pointer;'
            +'background:'+(i===cur?'#fff':'rgba(255,255,255,0.3)')+';';
          dot.addEventListener('click',function(){cur=i;_render();});
          row.appendChild(dot);
        });
        ov.appendChild(row);
      }
    }
    _render();
    ov.addEventListener('click',function(e){if(e.target===ov)ov.remove();});
    document.body.appendChild(ov);
  }

  // Strip out items that can't render well inline (webp loads-forever in <video>,
  // and animation duplicates across formats just add noise).
  function _filterStripItems(items){
    if(!items||!items.length)return [];
    var _animPri={gif:2,mp4:1};  // webp absent → priority 0 → never shown
    var _bestAnimExt=null;
    items.forEach(function(i){
      if(i.type==='animation'&&i.ext!=='webp'){
        var p=_animPri[i.ext]||0;
        if(p>0&&(!_bestAnimExt||(p>(_animPri[_bestAnimExt]||0))))_bestAnimExt=i.ext;
      }
    });
    var _animShown=false;
    var seen={};
    var out=[];
    items.forEach(function(item){
      // Hard exclude webp regardless of type/ext casing
      if(item.ext==='webp')return;
      if(item.type==='animation'){
        if(item.ext===_bestAnimExt&&!_animShown){out.push(item);_animShown=true;}
        // skip all other animation formats (duplicates)
      } else {
        if(!seen[item.id]){seen[item.id]=true;out.push(item);}
      }
    });
    return out;
  }

  // Build thumbnail strip
  function _showStrip(items){
    if(_strip){_strip.remove();_strip=null;}
    if(!items||!items.length)return;

    items=_filterStripItems(items);
    if(!items.length)return;

    var strip=document.createElement('div');
    strip.style.cssText='position:fixed;right:16px;top:50%;transform:translateY(-50%);z-index:2147483640;'
      +'display:flex;flex-direction:column;gap:8px;align-items:flex-end;';

    items.forEach(function(item,i){
      var isVideo=(item.ext==='mp4'||item.ext==='webm'||item.type==='video'||item.type==='multicamera');
      var wrap=document.createElement('div');
      wrap.setAttribute('data-pb-item-id',item.id||'');
      wrap.style.cssText='width:72px;height:72px;border-radius:10px;overflow:hidden;'
        +'border:2px solid rgba(255,255,255,0.2);cursor:pointer;position:relative;'
        +'background:#111;box-shadow:0 4px 16px rgba(0,0,0,0.5);'
        +'transition:transform 0.15s,border-color 0.15s;flex-shrink:0;';
      wrap.addEventListener('mouseover',function(){wrap.style.transform='scale(1.08)';wrap.style.borderColor='#7c3aed';});
      wrap.addEventListener('mouseout',function(){wrap.style.transform='';wrap.style.borderColor='rgba(255,255,255,0.2)';});
      wrap.addEventListener('click',function(){_openFull(items,i);});

      var thumb=document.createElement('img');
      thumb.src='/media/thumbnail/'+item.id;
      thumb.style.cssText='width:100%;height:100%;object-fit:cover;display:block;';
      // Hide the entire wrap (including play badge) when thumbnail fails to load
      thumb.onerror=function(){wrap.style.display='none';};
      wrap.appendChild(thumb);

      if(isVideo){
        var badge=document.createElement('div');
        badge.style.cssText='position:absolute;inset:0;display:flex;align-items:center;'
          +'justify-content:center;background:rgba(0,0,0,0.35);';
        badge.innerHTML='<svg width="24" height="24" viewBox="0 0 24 24" fill="white">'
          +'<circle cx="12" cy="12" r="10" fill="rgba(0,0,0,0.4)"/>'
          +'<polygon points="10,8 16,12 10,16" fill="white"/></svg>';
        wrap.appendChild(badge);
      }

      strip.appendChild(wrap);
    });

    document.body.appendChild(strip);
    _strip=strip;
  }

  // Append livemode video thumbnail(s) to existing strip
  function _appendToStrip(items){
    if(!_strip||!items||!items.length)return;
    items=_filterStripItems(items);
    if(!items.length)return;
    /* Build set of existing item IDs already in the strip to skip duplicates */
    var existing={};
    var existingWraps=_strip.querySelectorAll('[data-pb-item-id]');
    for(var k=0;k<existingWraps.length;k++){
      existing[existingWraps[k].getAttribute('data-pb-item-id')]=true;
    }
    items.forEach(function(item,i){
      if(item&&item.id&&existing[item.id])return;
      var isVideo=(item.ext==='mp4'||item.ext==='webm'||item.type==='video');
      var wrap=document.createElement('div');
      wrap.setAttribute('data-pb-item-id',item.id||'');
      wrap.style.cssText='width:72px;height:72px;border-radius:10px;overflow:hidden;'
        +'border:2px solid rgba(124,58,237,0.6);cursor:pointer;position:relative;'
        +'background:#111;box-shadow:0 4px 16px rgba(0,0,0,0.5);flex-shrink:0;';
      wrap.addEventListener('mouseover',function(){wrap.style.transform='scale(1.08)';wrap.style.borderColor='#7c3aed';});
      wrap.addEventListener('mouseout',function(){wrap.style.transform='';wrap.style.borderColor='rgba(124,58,237,0.6)';});
      wrap.addEventListener('click',function(){_openFull(items,i);});
      var thumb=document.createElement('img');
      thumb.src='/media/thumbnail/'+item.id;
      thumb.style.cssText='width:100%;height:100%;object-fit:cover;display:block;';
      thumb.onerror=function(){wrap.style.display='none';};
      wrap.appendChild(thumb);
      if(isVideo){
        var badge=document.createElement('div');
        badge.style.cssText='position:absolute;inset:0;display:flex;align-items:center;'
          +'justify-content:center;background:rgba(0,0,0,0.35);pointer-events:none;';
        badge.innerHTML='<svg width="24" height="24" viewBox="0 0 24 24" fill="white">'
          +'<circle cx="12" cy="12" r="10" fill="rgba(0,0,0,0.4)"/>'
          +'<polygon points="10,8 16,12 10,16" fill="white"/></svg>';
        wrap.appendChild(badge);
      }
      _strip.appendChild(wrap);
    });
  }

  // Clear strip when user navigates back to main menu
  function _clearOnNav(){
    var h=window.location.hash;
    if(h===''||h==='#'||h==='#/'){
      if(_liveLoadingWrap){_liveLoadingWrap.remove();_liveLoadingWrap=null;}
      if(_strip){_strip.remove();_strip=null;}
      // Note: _printPrev is intentionally NOT cleared here because the countdown
      // runs as an overlay on the home route (#/), so the hash stays #/ the whole time.
      // Preview is hidden via SSE events (present/finished states) instead.
    }
  }
  // Both hashchange (standard) and polling (catches pushState-based navigation)
  window.addEventListener('hashchange',_clearOnNav);
  setInterval(_clearOnNav,500);

  // Listen to SSE — use native EventSource to bypass the retake filter (filter is for Vue only)
  var _es=new (window._NativeEventSource||EventSource)('/api/sse');
  _es.addEventListener('ProcessStateinfo',function(e){
    try{
      var d=JSON.parse(e.data);
      var items=d&&d.jobmodel&&d.jobmodel.result_items;
      var jobTyp=d.jobmodel&&d.jobmodel.typ;
      var isAutoVideo=(jobTyp==='video');
      // ── Approval auto-skip countdown ────────────────────────────
      if(!isAutoVideo){
        if(d.target==='approval'){
          window._pbCaptureActive=true;
          var _to=15;
          try{_to=(d.jobmodel.configuration_set&&d.jobmodel.configuration_set.jobcontrol&&d.jobmodel.configuration_set.jobcontrol.approve_autoconfirm_timeout)||15;}catch(e){}
          _startApprovalCountdown(_to);
        } else if(d.target==='counting'||d.target==='capture'||d.target==='completed'){
          window._pbCaptureActive=true;
          _stopApprovalCountdown();
        } else if(d.target==='present'||d.target==='finished'){
          window._pbCaptureActive=false;
          _stopApprovalCountdown();
        }
        // Remove AI/Multi-Angle/Superzoom buttons during capture flow (covers approval where hash stays #/)
        if(window._pbCaptureActive){
          var aiBtn=document.getElementById('_pb_ai_action_btn');
          if(aiBtn&&aiBtn.parentNode)aiBtn.parentNode.removeChild(aiBtn);
          var maBtn=document.getElementById('_pb_multiangle_action_btn');
          if(maBtn&&maBtn.parentNode)maBtn.parentNode.removeChild(maBtn);
          var szBtn=document.getElementById('_pb_superzoom_action_btn');
          if(szBtn&&szBtn.parentNode)szBtn.parentNode.removeChild(szBtn);
        }
      }
      // ── End approval countdown ──────────────────────────────────
      if(d.target==='present'&&items&&items.length&&!isAutoVideo){
        // Show review overlay — backend is paused waiting for continue/abort
        _showReview(items,d.jobmodel);
      } else if((d.target==='present'||d.target==='finished')&&items&&items.length){
        // Livemode auto-job: replace loading spinner + append thumbnail
        // Only replace when spinner exists (_liveLoadingWrap!=null); user-triggered video goes to _showStrip below
        if(isAutoVideo&&_strip&&_liveLoadingWrap){
          _replaceLiveLoading(items);
        } else if(isAutoVideo&&_strip){
          // Strip already exists from main job (user took longer to confirm review than
          // boomerang took to finish — placeholder was never added). Just append the
          // boomerang/livemode items rather than rebuilding the strip with only those.
          _appendToStrip(items);
        } else if(_retakeAction){
          // Full retake: fire new action. Keep _retakeAction set so
          // EventSource proxy stays blocking until counting arrives.
          var _ra=_retakeAction;
          if(window._pbFireAction)window._pbFireAction(_ra.type,_ra.idx);
        } else if(isAutoVideo){
          // Auto-video finished but no strip yet (main job still pending or aborted).
          // Don't clobber anything — main job will create the strip when it finishes.
          /* skip */
        } else if(!window._pbRetaking){
          // Normal finish: show strip
          _hidePrintPreview();
          _showStrip(items);
        }
        // If _pbRetaking && !_retakeAction: partial retake in progress,
        // backend will fire counting when new job starts
      } else if(d.target==='present'||d.target==='finished'){
        // Job finished without results (e.g. aborted) — clean up preview
        _hidePrintPreview();
      } else if(d.target==='completed'&&isAutoVideo&&_strip){
        // Livemode started rendering — show spinner placeholder
        _addLiveLoadingPlaceholder();
      } else if((d.target==='capture'||d.target==='completed')&&!isAutoVideo&&_printPrev&&_printPrevSlots.length>0){
        // Freeze slot immediately after capture — replace live camera with still approval photo
        var allUuids=d.jobmodel&&d.jobmodel.capture_uuids||[];
        var allSlotIds=d.jobmodel&&d.jobmodel.slot_item_ids||[];
        _updatePrintPreviewSlot(allUuids,allSlotIds);
      } else if(d.target==='counting'){
        if(!isAutoVideo){
          _retakeAction=null;
          // For partial retake keep _pbRetaking=true — Vue stays suppressed until user clicks Lanjutkan.
          // For full retake (abort+restart), release so Vue can handle the new capture flow.
          if(!window._pbPartialRetaking) window._pbRetaking=false;
          if(_strip){_strip.remove();_strip=null;}
          _showPrintPreview(d.jobmodel);
        }
      }
    }catch(ex){}
  });

  // Expose strip clear so external scripts (e.g. boomerang recording UI) can clear it before navigating
  window._pbClearStrip=function(){
    if(_strip){_strip.remove();_strip=null;}
    if(_liveLoadingWrap){_liveLoadingWrap.remove();_liveLoadingWrap=null;}
  };
})();
</script>"""


@static_router.get("/private.css")
def ui_private_css():
    """
    if private.css exists return the file content, otherwise send empty response to avoid 404
    """
    path = Path(USERDATA_PATH, "private.css")
    headers = {"Cache-Control": "no-store, no-cache, must-revalidate"}
    if not path.is_file():
        return Response("/* placeholder. create private.css in userdata folder to customize css */", headers=headers)
    else:
        return FileResponse(path=path, headers=headers)


def _make_print_confirm_script(action_index: int = 1) -> str:
    """Return JS that intercepts the Print Copies share call and shows a confirm() dialog
    instead of direct-printing. Used when print_payment_enabled=false (e.g. Event Mode) to
    avoid accidental print triggers from misclicks."""
    return f"""<script>
(function(){{
  var _aidx={action_index};
  var _shareRe=new RegExp('/api/share/actions/([0-9a-f\\\\-]+)/'+_aidx+'(\\\\?.*)?$');
  var _blocked=false;
  console.log('[PB-PRINT-CONFIRM] script loaded aidx='+_aidx);

  var _xo=XMLHttpRequest.prototype.open;
  var _xs=XMLHttpRequest.prototype.send;
  var _of=window.fetch;

  function _firePrint(mid){{
    console.log('[PB-PRINT-CONFIRM] firing print mid='+mid);
    _blocked=true;
    var r=new XMLHttpRequest();
    _xo.call(r,'POST','/api/share/actions/'+mid+'/'+_aidx);
    r.setRequestHeader('Content-Type','application/json');
    _xs.call(r,JSON.stringify({{copies:'1'}}));
    setTimeout(function(){{_blocked=false;}},500);
  }}

  function _confirmAndFire(mid){{
    if(confirm('Cetak foto ini sekarang?\\n\\nKlik OK untuk lanjut, Cancel untuk batal.')){{
      _firePrint(mid);
    }}
  }}

  XMLHttpRequest.prototype.open=function(method,url){{
    this._pbM=method;this._pbU=url;
    return _xo.apply(this,arguments);
  }};
  XMLHttpRequest.prototype.send=function(body){{
    if(!_blocked&&this._pbM&&this._pbM.toUpperCase()==='POST'){{
      var m=(this._pbU||'').match(_shareRe);
      if(m){{
        console.log('[PB-PRINT-CONFIRM] XHR intercepted mid='+m[1]);
        _confirmAndFire(m[1]);
        return;
      }}
    }}
    return _xs.apply(this,arguments);
  }};

  window.fetch=function(url,opts){{
    if(!_blocked&&typeof url==='string'&&opts&&(opts.method||'').toUpperCase()==='POST'){{
      var m=url.match(_shareRe);
      if(m){{
        console.log('[PB-PRINT-CONFIRM] fetch intercepted mid='+m[1]);
        _confirmAndFire(m[1]);
        return Promise.resolve(new Response('{{}}',{{status:200}}));
      }}
    }}
    return _of.apply(window,arguments);
  }};
}})();
</script>"""


def _make_print_payment_script(price_per_copy: int, action_index: int, bypass_enabled: bool = False) -> str:
    """Return JS that intercepts the Print Copies share call and shows QRIS payment dialog.
    Uses MutationObserver button-level interception (most reliable) + XHR/fetch fallback."""
    _bypass_js = "true" if bypass_enabled else "false"
    return f"""<script>
(function(){{
  var _ppc={price_per_copy};
  var _aidx={action_index};
  var _bypass={_bypass_js};
  var _shareRe=new RegExp('/api/share/actions/([0-9a-f\\\\-]+)/'+_aidx+'(\\\\?.*)?$');
  console.log('[PB-PRINT] script loaded ppc='+_ppc+' aidx='+_aidx);

  // ── Capture originals ───────────────────────────────────────────
  var _xo=XMLHttpRequest.prototype.open;
  var _xs=XMLHttpRequest.prototype.send;
  var _of=window.fetch;
  var _blocked=false;

  // ── Re-fire print after payment ──────────────────────────────────
  function _firePrint(mid,qty){{
    console.log('[PB-PRINT] firing print mid='+mid+' qty='+qty);
    _blocked=true;
    var r=new XMLHttpRequest();
    _xo.call(r,'POST','/api/share/actions/'+mid+'/'+_aidx);
    r.setRequestHeader('Content-Type','application/json');
    _xs.call(r,JSON.stringify({{copies:String(qty)}}));
    setTimeout(function(){{_blocked=false;}},500);
  }}

  // ── XHR interception ────────────────────────────────────────────
  XMLHttpRequest.prototype.open=function(method,url){{
    this._pbM=method;this._pbU=url;
    return _xo.apply(this,arguments);
  }};
  XMLHttpRequest.prototype.send=function(body){{
    if(!_blocked&&this._pbM&&this._pbM.toUpperCase()==='POST'){{
      var m=(this._pbU||'').match(_shareRe);
      if(m){{
        var mid=m[1],qty=1;
        try{{var b=typeof body==='string'?JSON.parse(body):{{}};qty=parseInt(b.copies)||1;}}catch(e){{}}
        console.log('[PB-PRINT] XHR intercepted mid='+mid+' qty='+qty);
        _showPayDialog(mid,qty);
        return;
      }}
    }}
    return _xs.apply(this,arguments);
  }};

  // ── fetch interception ───────────────────────────────────────────
  window.fetch=function(url,opts){{
    if(!_blocked&&typeof url==='string'&&opts&&(opts.method||'').toUpperCase()==='POST'){{
      var m=url.match(_shareRe);
      if(m){{
        var mid=m[1],qty=1;
        try{{var b=typeof opts.body==='string'?JSON.parse(opts.body):{{}};qty=parseInt(b.copies)||1;}}catch(e){{}}
        console.log('[PB-PRINT] fetch intercepted mid='+mid+' qty='+qty);
        _showPayDialog(mid,qty);
        return Promise.resolve(new Response('{{}}',{{status:200}}));
      }}
    }}
    return _of.apply(window,arguments);
  }};

  // ── Document-level capture — fires before ANY handler on target ──
  function _extractMediaId(){{
    var h=window.location.hash||'';
    var m=h.match(/([0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}})/i);
    if(m)return m[1];
    var imgs=document.querySelectorAll('img[src*="/media/"]');
    for(var i=0;i<imgs.length;i++){{
      var sm=imgs[i].src.match(/\/media\/[a-z]+\/([0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}})/i);
      if(sm)return sm[1];
    }}
    return '';
  }}

  document.addEventListener('click',function(e){{
    if(_blocked)return;
    var el=e.target;
    // Walk up max 4 levels to find the button
    for(var i=0;i<4;i++){{
      if(!el||el===document.body)break;
      var tag=(el.tagName||'').toLowerCase();
      var role=(el.getAttribute&&el.getAttribute('role'))||'';
      if(tag==='button'||role==='button'){{
        var txt=(el.textContent||el.innerText||'').toLowerCase();
        if(txt.indexOf('print copies')>=0||txt.indexOf('cetak')>=0){{
          var mid=_extractMediaId();
          console.log('[PB-PRINT] doc-capture hit txt="'+txt.trim()+'" mid='+mid);
          if(!mid)return; // can't identify item — let Quasar handle it
          e.stopImmediatePropagation();
          e.preventDefault();
          _showQtyDialog(mid);
          return;
        }}
        break;
      }}
      el=el.parentElement;
    }}
  }},true);

  // ── Dialog helpers ───────────────────────────────────────────────
  function _fmt(n){{return 'Rp\u00a0'+n.toLocaleString('id-ID');}}

  function _showQtyDialog(mid){{
    if(document.getElementById('__pb_print_pay__'))return;
    var qty=1;

    var ov=document.createElement('div');
    ov.id='__pb_print_pay__';
    ov.style.cssText='position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,0.75);'
      +'display:flex;align-items:center;justify-content:center;';

    var box=document.createElement('div');
    box.style.cssText='background:#16162a;border-radius:20px;padding:28px;width:320px;max-width:92vw;'
      +'box-shadow:0 24px 80px rgba(0,0,0,0.8);border:1px solid rgba(255,255,255,0.08);'
      +'display:flex;flex-direction:column;align-items:center;gap:16px;';

    var title=document.createElement('div');
    title.style.cssText='font-size:18px;font-weight:800;color:#fff;';
    title.textContent='\\uD83D\\uDDC8 Cetak Foto';
    box.appendChild(title);

    // Quantity row
    var qrow=document.createElement('div');
    qrow.style.cssText='display:flex;align-items:center;gap:16px;';
    var btnM=document.createElement('button');
    btnM.textContent='\\u2212';
    btnM.style.cssText='width:40px;height:40px;border-radius:50%;border:none;background:rgba(255,255,255,0.1);'
      +'color:#fff;font-size:20px;font-weight:700;cursor:pointer;';
    var qtyEl=document.createElement('div');
    qtyEl.style.cssText='font-size:32px;font-weight:800;color:#fff;min-width:48px;text-align:center;';
    qtyEl.textContent='1';
    var btnP=document.createElement('button');
    btnP.textContent='\\u002B';
    btnP.style.cssText=btnM.style.cssText;
    qrow.appendChild(btnM);qrow.appendChild(qtyEl);qrow.appendChild(btnP);
    box.appendChild(qrow);

    // Price
    var priceEl=document.createElement('div');
    priceEl.style.cssText='font-size:13px;color:rgba(255,255,255,0.5);';
    priceEl.textContent='1 lembar \\u00d7 '+_fmt(_ppc)+' = '+_fmt(_ppc);
    box.appendChild(priceEl);

    var totalEl=document.createElement('div');
    totalEl.style.cssText='font-size:28px;font-weight:800;color:#a78bfa;';
    totalEl.textContent=_fmt(_ppc);
    box.appendChild(totalEl);

    function _upd(){{
      qtyEl.textContent=qty;
      priceEl.textContent=qty+' lembar \\u00d7 '+_fmt(_ppc);
      totalEl.textContent=_fmt(qty*_ppc);
    }}
    btnM.addEventListener('click',function(){{if(qty>1){{qty--;_upd();}}}});
    btnP.addEventListener('click',function(){{if(qty<20){{qty++;_upd();}}}});

    // Action buttons
    var brow=document.createElement('div');
    brow.style.cssText='display:flex;gap:10px;width:100%;margin-top:4px;';
    var btnC=document.createElement('button');
    btnC.textContent='Batal';
    btnC.style.cssText='flex:1;background:rgba(255,255,255,0.07);color:rgba(255,255,255,0.6);'
      +'border:none;border-radius:12px;padding:13px;font-size:14px;font-weight:600;cursor:pointer;';
    btnC.addEventListener('click',function(){{ov.remove();}});
    var btnOk=document.createElement('button');
    btnOk.textContent='Lanjut Bayar \\u2192';
    btnOk.style.cssText='flex:2;background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;'
      +'border:none;border-radius:12px;padding:13px;font-size:14px;font-weight:700;cursor:pointer;';
    btnOk.addEventListener('click',function(){{ov.remove();_showPayDialog(mid,qty);}});
    brow.appendChild(btnC);brow.appendChild(btnOk);
    box.appendChild(brow);
    if(_bypass){{
      var btnBypass=document.createElement('button');
      btnBypass.textContent='Bypass (Dev)';
      btnBypass.style.cssText='width:100%;background:rgba(255,200,0,0.12);color:rgba(255,200,0,0.7);'
        +'border:1px dashed rgba(255,200,0,0.3);border-radius:10px;padding:9px;font-size:12px;'
        +'font-weight:600;cursor:pointer;margin-top:2px;';
      btnBypass.addEventListener('click',function(){{ov.remove();_firePrint(mid,qty);}});
      box.appendChild(btnBypass);
    }}
    ov.appendChild(box);document.body.appendChild(ov);
  }}

  function _showPayDialog(mid,qty){{
    if(document.getElementById('__pb_print_pay__'))return;
    var ov=document.createElement('div');
    ov.id='__pb_print_pay__';
    ov.style.cssText='position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,0.75);'
      +'display:flex;align-items:center;justify-content:center;';

    var box=document.createElement('div');
    box.style.cssText='background:#16162a;border-radius:20px;padding:28px;width:320px;max-width:92vw;'
      +'box-shadow:0 24px 80px rgba(0,0,0,0.8);border:1px solid rgba(255,255,255,0.08);'
      +'display:flex;flex-direction:column;align-items:center;gap:16px;';

    var title=document.createElement('div');
    title.style.cssText='font-size:18px;font-weight:800;color:#fff;';
    title.textContent='\\uD83D\\uDDC8 Pembayaran Cetak';
    box.appendChild(title);

    var card=document.createElement('div');
    card.style.cssText='width:100%;background:rgba(124,58,237,0.1);border:1px solid rgba(124,58,237,0.3);'
      +'border-radius:12px;padding:16px;text-align:center;';
    card.innerHTML='<div style="font-size:13px;color:rgba(255,255,255,0.45);margin-bottom:4px;">'+qty+' lembar \\u00d7 '+_fmt(_ppc)+'</div>'
      +'<div style="font-size:28px;font-weight:800;color:#a78bfa;">'+_fmt(qty*_ppc)+'</div>';
    box.appendChild(card);

    var qrWrap=document.createElement('div');
    qrWrap.style.cssText='display:none;flex-direction:column;align-items:center;gap:8px;';
    var qrImg=document.createElement('img');
    qrImg.style.cssText='width:200px;height:200px;border-radius:10px;border:3px solid #fff;';
    var qrNote=document.createElement('div');
    qrNote.style.cssText='font-size:11px;color:rgba(255,255,255,0.4);text-align:center;';
    qrNote.textContent='Scan QRIS dengan e-wallet / m-banking';
    var qrStatus=document.createElement('div');
    qrStatus.style.cssText='font-size:13px;font-weight:600;color:rgba(255,255,255,0.6);text-align:center;';
    qrStatus.textContent='Menunggu pembayaran...';
    qrWrap.appendChild(qrImg);qrWrap.appendChild(qrNote);qrWrap.appendChild(qrStatus);
    box.appendChild(qrWrap);

    var brow=document.createElement('div');
    brow.style.cssText='display:flex;gap:10px;width:100%;';
    var btnC=document.createElement('button');
    btnC.textContent='Batal';
    btnC.style.cssText='flex:1;background:rgba(255,255,255,0.07);color:rgba(255,255,255,0.6);'
      +'border:none;border-radius:12px;padding:13px;font-size:14px;font-weight:600;cursor:pointer;';
    var btnPay=document.createElement('button');
    btnPay.textContent='Bayar \\u2192';
    btnPay.style.cssText='flex:2;background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;'
      +'border:none;border-radius:12px;padding:13px;font-size:14px;font-weight:700;cursor:pointer;';
    brow.appendChild(btnC);brow.appendChild(btnPay);
    box.appendChild(brow);
    ov.appendChild(box);document.body.appendChild(ov);

    var _poll=null;
    function _stopPoll(){{clearInterval(_poll);_poll=null;}}
    btnC.addEventListener('click',function(){{_stopPoll();ov.remove();}});
    btnPay.addEventListener('click',function(){{
      btnPay.disabled=true;btnPay.textContent='Membuat QR...';
      var r=new XMLHttpRequest();
      _xo.call(r,'POST','/payment/print/create?mediaitem_id='+mid+'&quantity='+qty);
      r.onload=function(){{
        var d;try{{d=JSON.parse(r.responseText);}}catch(e){{d={{}};}}
        if(!d.payment_id){{
          btnPay.disabled=false;btnPay.textContent='Bayar \\u2192';
          qrStatus.textContent='Gagal: '+(d.detail||'coba lagi');
          qrStatus.style.color='#f87171';
          qrWrap.style.display='flex';
          return;
        }}
        qrImg.src=d.qr_image;
        qrWrap.style.display='flex';
        btnPay.style.display='none';
        btnC.textContent='Tutup';
        _poll=setInterval(function(){{
          var p=new XMLHttpRequest();
          _xo.call(p,'GET','/payment/print/status/'+d.payment_id);
          p.onload=function(){{
            var s;try{{s=JSON.parse(p.responseText);}}catch(e){{s={{}};}}
            if(s.status==='paid'){{
              _stopPoll();
              qrImg.style.opacity='0.25';
              qrStatus.style.color='#4ade80';
              qrStatus.textContent='\\u2713 Pembayaran berhasil! Mencetak...';
              setTimeout(function(){{ov.remove();_firePrint(mid,qty);}},1500);
            }}
          }};
          _xs.call(p,null);
        }},2000);
      }};
      r.onerror=function(){{btnPay.disabled=false;btnPay.textContent='Bayar \\u2192';}};
      _xs.call(r,null);
    }});
  }}
}})();
</script>"""


@static_router.get("/qr")
def qr_page():
    """Serve QR code download page."""
    return FileResponse(path=_QRPAGE_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/")
def index(request: Request):
    """Serve SPA, welcome page, or payment gate depending on session state."""
    from ..appconfig import appconfig
    from ..services.session_service import session_service

    # Mutually exclusive: pay-script if print payment enabled, otherwise confirm-script (avoid misclick).
    if appconfig.xendit.print_payment_enabled:
        _print_pay_script = _make_print_payment_script(appconfig.xendit.print_price_per_copy, 1, appconfig.xendit.dev_bypass_payment)
    else:
        _print_pay_script = _make_print_confirm_script(1)

    # Event mode — bypass all payment, serve SPA with auto-return script
    if appconfig.misc.event_mode:
        html = _SPA_INDEX.read_text(encoding="utf-8")
        event_script = _make_event_mode_script(appconfig.misc.event_mode_return_delay_seconds, appconfig.misc.event_mode_idle_timeout_seconds)
        html = html.replace("</body>", _ITEMPRESENTER_CSS + _FRAME_SELECTOR_SCRIPT + _TUTORIAL_SCRIPT + event_script + _QR_BUTTON_SCRIPT + _RESULT_THUMBS_SCRIPT + _print_pay_script + _AI_BUTTON_SCRIPT + _MULTIANGLE_BUTTON_SCRIPT + _SUPERZOOM_BUTTON_SCRIPT + _AR_BUTTON_SCRIPT + _SESSION_SHARE_SCRIPT + _TOOLS_QUICKLINKS_SCRIPT + "</body>", 1)
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    # If session paywall is not active, serve SPA directly with QR button injected
    if not (appconfig.xendit.enabled and appconfig.xendit.session_payment_enabled):
        html = _SPA_INDEX.read_text(encoding="utf-8")
        html = html.replace("</body>", _ITEMPRESENTER_CSS + _FRAME_SELECTOR_SCRIPT + _TUTORIAL_SCRIPT + _QR_BUTTON_SCRIPT + _RESULT_THUMBS_SCRIPT + _print_pay_script + _AI_BUTTON_SCRIPT + _MULTIANGLE_BUTTON_SCRIPT + _SUPERZOOM_BUTTON_SCRIPT + _AR_BUTTON_SCRIPT + _SESSION_SHARE_SCRIPT + _TOOLS_QUICKLINKS_SCRIPT + "</body>", 1)
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    session_token = request.cookies.get("pb_session", "")
    if session_service.is_valid(session_token):
        remaining = session_service.get_remaining_seconds(session_token)
        return _serve_spa_with_timer(remaining)

    # No valid session — show welcome page with quick-links injected
    html = _WELCOME_INDEX.read_text(encoding="utf-8")
    html = html.replace("</body>", _TOOLS_QUICKLINKS_SCRIPT + "</body>", 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@static_router.get("/theme")
def theme_select(request: Request):
    """Serve layout/theme selection page."""
    from ..appconfig import appconfig
    from ..services.session_service import session_service

    if appconfig.misc.event_mode or not (appconfig.xendit.enabled and appconfig.xendit.session_payment_enabled):
        return FileResponse(path=_SPA_INDEX, headers={"Cache-Control": "no-cache"})

    _NO_CACHE = {"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"}
    session_token = request.cookies.get("pb_session", "")
    if session_service.is_valid(session_token):
        # Already has a session — show theme selector
        return FileResponse(path=_THEME_INDEX, headers=_NO_CACHE)

    # No session yet — redirect back to start
    return FileResponse(path=_WELCOME_INDEX, headers=_NO_CACHE)


@static_router.get("/select")
def select_feature(request: Request):
    """Serve feature selection page."""
    from ..appconfig import appconfig
    from ..services.session_service import session_service

    if appconfig.misc.event_mode or not (appconfig.xendit.enabled and appconfig.xendit.session_payment_enabled):
        return FileResponse(path=_SPA_INDEX, headers={"Cache-Control": "no-cache"})

    session_token = request.cookies.get("pb_session", "")
    if session_service.is_valid(session_token):
        remaining = session_service.get_remaining_seconds(session_token)
        return _serve_spa_with_timer(remaining)

    return FileResponse(path=_SELECT_INDEX, headers={"Cache-Control": "no-store"})


_AI_BUTTON_SCRIPT = """<script>
(function(){
  var _AI_KEY = 'pb_ai_profiles';
  var _cfg = null;
  var _uiCfg = null;

  /* ── Load config + profiles ── */
  function _loadCfg(cb){
    fetch('/api/config').then(function(r){return r.json();}).then(cb).catch(function(){});
  }
  function _loadProfiles(){
    try{ return JSON.parse(localStorage.getItem(_AI_KEY)||'null') || _defaultProfiles(); }
    catch(e){ return _defaultProfiles(); }
  }
  function _defaultProfiles(){
    return [
      {id:'p1',name:'Image Generator',enabled:true, type:'image_generator',provider:'replicate',model:'black-forest-labs/flux-schnell',description:'Buat gambar baru dari foto referensi.'},
      {id:'p2',name:'Image to Video', enabled:false,type:'image_to_video', provider:'replicate',model:'stability-ai/stable-video-diffusion',description:'Ubah foto jadi video animasi singkat.'},
    ];
  }

  /* ── Build the AI action button ── */
  function _buildBtn(){
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.id = '_pb_ai_action_btn';
    // Match Quasar QBtn structure so it looks native
    btn.className = 'q-btn q-btn-item non-selectable no-outline q-btn--rounded q-btn--actionable q-focusable q-hoverable no-caps action-button col-auto glass-effect bg-primary';
    btn.style.cssText = 'background:color-mix(in srgb,#7c3aed 40%,transparent)!important;';
    btn.innerHTML =
      '<span class="q-focus-helper"></span>'
      +'<span class="q-btn__content text-center col items-center q-anchor--skip justify-center row" style="flex-direction:column;gap:4px">'
      +'<span style="font-size:5.5rem;line-height:1;display:block">🤖</span>'
      +'<div style="font-size:1rem">AI</div>'
      +'</span>';
    btn.onclick = function(){ _openOverlay(); };
    return btn;
  }

  function _canShow(){
    // Block during capture flow (counting/capture/approval/completed/present — set by _RESULT_THUMBS_SCRIPT)
    if(window._pbCaptureActive) return false;
    var h = location.hash || '';
    if(/itempresenter|gallery|standalone/.test(h)) return false;
    return true;
  }

  /* ── Inject button — checks DOM each time so Vue re-renders are handled ── */
  function _inject(cfg){
    if(cfg) _uiCfg = (cfg.uisettings) || {};
    if(!_canShow()) return;
    var ui = _uiCfg || {};
    if(ui.show_action_ai === false) return;
    var container = document.querySelector('.action-buttons');
    if(!container) return;
    if(document.getElementById('_pb_ai_action_btn')) return;
    container.appendChild(_buildBtn());
  }

  /* ── Overlay (profile picker) ── */
  var _selectedProfile = null;

  function _openOverlay(){
    var ov = document.getElementById('_pb_ai_ov');
    if(ov) { _renderProfiles(); ov.style.display='flex'; return; }
    // Build overlay DOM
    ov = document.createElement('div');
    ov.id = '_pb_ai_ov';
    ov.style.cssText = 'position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.75);backdrop-filter:blur(8px);display:flex;align-items:center;justify-content:center;padding:20px;font-family:system-ui,sans-serif;';
    ov.innerHTML =
      '<div style="background:#0d0d1a;border:1px solid rgba(139,92,246,.35);border-radius:22px;padding:28px 24px;width:100%;max-width:480px;box-shadow:0 20px 60px rgba(0,0,0,.8)">'
      +'<div style="font-size:20px;font-weight:800;margin-bottom:4px;background:linear-gradient(135deg,#c4b5fd,#60a5fa);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text">🤖 AI Generator</div>'
      +'<div style="font-size:12px;color:rgba(255,255,255,.4);margin-bottom:18px">Pilih AI profile untuk mulai. Konfigurasi di Processing Settings → AI Features.</div>'
      +'<div id="_pb_ai_profiles" style="display:flex;flex-direction:column;gap:8px;margin-bottom:18px"></div>'
      +'<div style="display:flex;gap:8px">'
      +'<button id="_pb_ai_back" style="flex:0 0 auto;padding:11px 18px;border-radius:10px;border:1px solid rgba(255,255,255,.15);background:none;color:rgba(255,255,255,.6);font-size:13px;font-weight:600;cursor:pointer">Batal</button>'
      +'<button id="_pb_ai_start" style="flex:1;padding:12px;border-radius:10px;border:none;background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;font-size:14px;font-weight:700;cursor:pointer;box-shadow:0 4px 16px rgba(124,58,237,.4)">🚀 Mulai</button>'
      +'</div>'
      +'</div>';
    document.body.appendChild(ov);
    document.getElementById('_pb_ai_back').onclick = function(){ ov.style.display='none'; };
    ov.addEventListener('click', function(e){ if(e.target===ov) ov.style.display='none'; });
    document.getElementById('_pb_ai_start').onclick = _startSession;
    _renderProfiles();
  }

  function _renderProfiles(){
    var list = document.getElementById('_pb_ai_profiles');
    if(!list) return;
    list.innerHTML = '';
    _selectedProfile = null;
    var profiles = _loadProfiles();
    var typeIcon = {image_generator:'🎨',image_to_video:'🎬',style_transfer:'🖌️',upscale:'🔍'};
    if(!profiles.length){
      list.innerHTML = '<div style="text-align:center;color:rgba(255,255,255,.3);padding:16px;font-size:13px">Belum ada profile. Tambahkan di Processing Settings → AI Features.</div>';
      return;
    }
    profiles.forEach(function(p){
      var card = document.createElement('div');
      var icon = typeIcon[p.type]||'🤖';
      var enabled = p.enabled !== false;
      card.style.cssText = 'display:flex;align-items:center;gap:12px;padding:12px 14px;border-radius:12px;border:1.5px solid rgba(255,255,255,.08);background:rgba(255,255,255,.03);cursor:'+(enabled?'pointer':'not-allowed')+';opacity:'+(enabled?'1':'0.45')+';transition:border-color .15s,background .15s';
      card.innerHTML = '<div style="font-size:24px;flex-shrink:0">'+icon+'</div>'
        +'<div style="flex:1"><div style="font-size:13px;font-weight:700;margin-bottom:2px">'+_esc(p.name)+'</div>'
        +'<div style="font-size:11px;color:rgba(255,255,255,.35)">'+_esc(p.description||p.model)+'</div></div>'
        +'<div style="font-size:10px;font-weight:700;padding:2px 8px;border-radius:20px;flex-shrink:0;background:'+(enabled?'rgba(34,197,94,.15)':'rgba(255,255,255,.05)')+';color:'+(enabled?'#4ade80':'rgba(255,255,255,.3)')+'">'+( enabled?'Aktif':'Coming Soon')+'</div>';
      if(enabled){
        card.onclick = function(){
          document.querySelectorAll('#_pb_ai_profiles > div').forEach(function(c){ c.style.borderColor='rgba(255,255,255,.08)'; c.style.background='rgba(255,255,255,.03)'; });
          card.style.borderColor='#7c3aed'; card.style.background='rgba(124,58,237,.14)';
          _selectedProfile = p;
        };
      }
      list.appendChild(card);
    });
    // Auto-select first enabled
    var first = profiles.find(function(p){ return p.enabled !== false; });
    if(first){ _selectedProfile = first; list.querySelector('div[style*="pointer"]').style.borderColor='#7c3aed'; list.querySelector('div[style*="pointer"]').style.background='rgba(124,58,237,.14)'; }
  }

  function _startSession(){
    if(!_selectedProfile){
      var btn = document.getElementById('_pb_ai_start');
      btn.textContent='⚠️ Pilih profile dulu';
      setTimeout(function(){btn.textContent='🚀 Mulai';},1800);
      return;
    }
    var btn = document.getElementById('_pb_ai_start');
    btn.textContent='⏳ Segera hadir…';
    setTimeout(function(){
      btn.textContent='🚀 Mulai';
      document.getElementById('_pb_ai_ov').style.display='none';
      alert('🤖 AI Feature\\n\\nProfile: '+_selectedProfile.name+'\\nModel: '+_selectedProfile.model+'\\n\\nFitur ini sedang dalam pengembangan. Segera hadir!');
    },800);
  }

  function _esc(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

  /* ── Boot: wait for Vue to render .action-buttons ── */
  function _init(){
    _loadCfg(function(cfg){
      _cfg = cfg;
      _inject(cfg);
      // MutationObserver — re-inject after every Vue DOM update (route change, abort, retake)
      var obs = new MutationObserver(function(){
        if(_canShow() && document.querySelector('.action-buttons') && !document.getElementById('_pb_ai_action_btn')){
          _inject(null);
        }
      });
      obs.observe(document.body,{childList:true,subtree:true});
    });
  }

  if(document.body) _init();
  else document.addEventListener('DOMContentLoaded',_init);
})();
</script>"""

_MULTIANGLE_BUTTON_SCRIPT = """<script>
/* Multi-Angle action button — injected into Vue SPA home action-buttons row.
   Tapping triggers /api/actions/multiangle/0 which the frame selector intercepts
   to show the multi-angle layout picker. Multi-angle uses the same collage layout
   schema but assigns different cameras per slot via camera_slot_per_capture. */
(function(){
  var _cfg = null;
  var _uiCfg = null;

  function _loadCfg(cb){
    fetch('/api/config').then(function(r){return r.json();}).then(cb).catch(function(){});
  }

  function _buildBtn(){
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.id = '_pb_multiangle_action_btn';
    btn.className = 'q-btn q-btn-item non-selectable no-outline q-btn--rounded q-btn--actionable q-focusable q-hoverable no-caps action-button col-auto glass-effect bg-primary';
    btn.style.cssText = 'background:color-mix(in srgb,#0ea5e9 40%,transparent)!important;';
    btn.innerHTML =
      '<span class="q-focus-helper"></span>'
      +'<span class="q-btn__content text-center col items-center q-anchor--skip justify-center row" style="flex-direction:column;gap:4px">'
      +'<span style="font-size:5.5rem;line-height:1;display:block">📸</span>'
      +'<div style="font-size:1rem">Multi Angle</div>'
      +'</span>';
    btn.onclick = function(){
      if (typeof window._pbFireAction === 'function') {
        var r = new XMLHttpRequest();
        r.open('GET', '/api/actions/multiangle/0');
        r.send(null);
      } else {
        fetch('/api/actions/multiangle/0');
      }
    };
    return btn;
  }

  function _canShow(){
    if(window._pbCaptureActive) return false;
    var h = location.hash || '';
    if(/itempresenter|gallery|standalone/.test(h)) return false;
    return true;
  }

  /* ── Inject button — checks DOM each time so Vue re-renders are handled ── */
  function _inject(cfg){
    if(cfg) _uiCfg = (cfg.uisettings) || {};
    if(!_canShow()) return;
    var ui = _uiCfg || {};
    if(ui.show_action_multiangle === false) return;
    var container = document.querySelector('.action-buttons');
    if(!container) return;
    if(document.getElementById('_pb_multiangle_action_btn')) return;
    container.appendChild(_buildBtn());
  }

  function _init(){
    _loadCfg(function(cfg){
      _cfg = cfg;
      _inject(cfg);
      // MutationObserver — re-inject after every Vue DOM update (route change, abort, retake)
      var obs = new MutationObserver(function(){
        if(_canShow() && document.querySelector('.action-buttons') && !document.getElementById('_pb_multiangle_action_btn')){
          _inject(null);
        }
      });
      obs.observe(document.body,{childList:true,subtree:true});
    });
  }

  if(document.body) _init();
  else document.addEventListener('DOMContentLoaded',_init);
})();
</script>"""

_SUPERZOOM_BUTTON_SCRIPT = """<script>
/* Superzoom action button — injected into Vue SPA home action-buttons row.
   Tapping triggers /api/actions/superzoom/0 directly (single-config, no layout picker). */
(function(){
  var _uiCfg = null;

  function _loadCfg(cb){
    fetch('/api/config').then(function(r){return r.json();}).then(cb).catch(function(){});
  }

  function _buildBtn(){
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.id = '_pb_superzoom_action_btn';
    btn.className = 'q-btn q-btn-item non-selectable no-outline q-btn--rounded q-btn--actionable q-focusable q-hoverable no-caps action-button col-auto glass-effect bg-primary';
    btn.style.cssText = 'background:color-mix(in srgb,#8b5cf6 40%,transparent)!important;';
    btn.innerHTML =
      '<span class="q-focus-helper"></span>'
      +'<span class="q-btn__content text-center col items-center q-anchor--skip justify-center row" style="flex-direction:column;gap:4px">'
      +'<span style="font-size:5.5rem;line-height:1;display:block">\\uD83D\\uDD2D</span>'
      +'<div style="font-size:1rem">Super Zoom</div>'
      +'</span>';
    btn.onclick = function(){
      if (typeof window._pbFireAction === 'function') {
        var r = new XMLHttpRequest();
        r.open('GET', '/api/actions/superzoom/0');
        r.send(null);
      } else {
        fetch('/api/actions/superzoom/0');
      }
    };
    return btn;
  }

  function _canShow(){
    if(window._pbCaptureActive) return false;
    var h = location.hash || '';
    if(/itempresenter|gallery|standalone/.test(h)) return false;
    return true;
  }

  function _inject(cfg){
    if(cfg) _uiCfg = (cfg.uisettings) || {};
    if(!_canShow()) return;
    var ui = _uiCfg || {};
    if(ui.show_action_superzoom === false) return;
    var container = document.querySelector('.action-buttons');
    if(!container) return;
    if(document.getElementById('_pb_superzoom_action_btn')) return;
    container.appendChild(_buildBtn());
  }

  function _init(){
    _loadCfg(function(cfg){
      _inject(cfg);
      var obs = new MutationObserver(function(){
        if(_canShow() && document.querySelector('.action-buttons') && !document.getElementById('_pb_superzoom_action_btn')){
          _inject(null);
        }
      });
      obs.observe(document.body,{childList:true,subtree:true});
    });
  }

  if(document.body) _init();
  else document.addEventListener('DOMContentLoaded',_init);
})();
</script>"""

_AR_BUTTON_SCRIPT = """<script>
/* AR Experience button — appears after capture completes (thumbnail strip shown).
   Watches for data-pb-item-id elements created by _RESULT_THUMBS_SCRIPT,
   then shows a floating "✨ AR" button that opens a QR modal for /ar/{id}. */
(function(){
  var _lastId = null;
  var _btn    = null;
  var _modal  = null;

  function _mkBtn(){
    var b = document.createElement('button');
    b.id = '_pb_ar_share_btn';
    b.style.cssText = 'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);'
      + 'z-index:2147483639;background:linear-gradient(135deg,#7c3aed,#ec4899);'
      + 'color:#fff;border:none;border-radius:999px;padding:12px 22px;'
      + 'font-size:14px;font-weight:700;cursor:pointer;'
      + 'box-shadow:0 6px 24px rgba(124,58,237,0.5);'
      + 'display:none;align-items:center;gap:8px;white-space:nowrap;'
      + 'font-family:system-ui,sans-serif;pointer-events:auto;';
    b.textContent = '\\u2728 AR Experience';
    b.onclick = _openModal;
    (document.documentElement || document.body).appendChild(b);
    return b;
  }

  function _ensureBtn(){
    if(!_btn || !_btn.isConnected) _btn = _mkBtn();
    return _btn;
  }

  function _show(id){
    _lastId = id;
    _ensureBtn().style.display = 'flex';
  }

  function _hide(){
    if(_btn) _btn.style.display = 'none';
    if(_modal){ _modal.remove(); _modal = null; }
  }

  function _openModal(){
    if(!_lastId) return;
    if(_modal){ _modal.remove(); _modal = null; }

    var ov = document.createElement('div');
    ov.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,0.85);'
      + 'display:flex;align-items:center;justify-content:center;padding:24px;font-family:system-ui,sans-serif;';
    ov.onclick = function(e){ if(e.target === ov){ ov.remove(); _modal = null; } };

    var box = document.createElement('div');
    box.style.cssText = 'background:#16162a;border:1px solid rgba(255,255,255,0.1);'
      + 'border-radius:20px;padding:28px 24px;max-width:340px;width:100%;'
      + 'text-align:center;color:#fff;';

    var arUrl = window.location.origin + '/ar/' + _lastId;

    box.innerHTML =
      '<h3 style="font-size:18px;font-weight:800;margin:0 0 6px 0;">\\u2728 AR Experience</h3>'
      + '<p style="font-size:12px;color:rgba(255,255,255,0.5);margin:0 0 16px 0;line-height:1.5;">'
      + 'Scan QR dengan HP untuk melihat foto hidup + download video!</p>'
      + '<div style="background:#fff;padding:12px;border-radius:14px;display:inline-block;margin-bottom:16px;">'
      + '<img src="/api/ar/' + _lastId + '/qr.png" '
      + 'style="display:block;width:200px;height:200px;" alt="AR QR Code"></div>'
      + '<div style="margin-bottom:16px;">'
      + '<a href="' + arUrl + '" target="_blank" '
      + 'style="color:#a78bfa;font-size:12px;text-decoration:none;'
      + 'border-bottom:1px solid rgba(167,139,250,0.4);">'
      + 'Buka langsung \\u2197</a></div>'
      + '<button id="_pb_ar_close_btn" '
      + 'style="width:100%;padding:11px;border:1px solid rgba(255,255,255,0.1);'
      + 'border-radius:12px;background:rgba(255,255,255,0.05);'
      + 'color:rgba(255,255,255,0.6);font-size:14px;cursor:pointer;">Tutup</button>';

    ov.appendChild(box);
    (document.documentElement || document.body).appendChild(ov);
    _modal = ov;
    box.querySelector('#_pb_ar_close_btn').onclick = function(){ ov.remove(); _modal = null; };
  }

  // Watch for strip thumbnail items (data-pb-item-id set by _RESULT_THUMBS_SCRIPT)
  var _obs = new MutationObserver(function(muts){
    for(var i = 0; i < muts.length; i++){
      var added = muts[i].addedNodes;
      for(var j = 0; j < added.length; j++){
        var n = added[j];
        if(n.nodeType !== 1) continue;
        var id = n.getAttribute && n.getAttribute('data-pb-item-id');
        if(!id){
          var f = n.querySelector && n.querySelector('[data-pb-item-id]');
          if(f) id = f.getAttribute('data-pb-item-id');
        }
        if(id){ _show(id); return; }
      }
    }
  });

  function _init(){
    _obs.observe(document.body, {childList: true, subtree: true});
    // Hide when a new capture starts (_pbCaptureActive set by _RESULT_THUMBS_SCRIPT)
    setInterval(function(){
      if(window._pbCaptureActive) _hide();
    }, 600);
  }

  if(document.body) _init();
  else document.addEventListener('DOMContentLoaded', _init);
})();
</script>"""

_SESSION_SHARE_SCRIPT = """<script>
/* Session gallery share/email — floating panel for Vue SPA gallery page.
   Only appears when on gallery route AND a pb_session cookie is present. */
(function(){
  function _cookie(name){
    var m=document.cookie.match(new RegExp('(?:^|;\\\\s*)'+name+'=([^;]+)'));
    return m?decodeURIComponent(m[1]):null;
  }
  function _isGalleryRoute(){
    var h=location.hash||'';
    var p=location.pathname||'';
    /* hash mode: #/gallery, #/gallery?, #/gallery/...; also covers #/standalone/gallery */
    if(/(^|#)\\/(?:standalone\\/)?gallery(\\b|$|\\?|\\/)/.test(h))return true;
    /* history mode fallback */
    if(/\\/(?:standalone\\/)?gallery(\\b|$|\\?|\\/)/.test(p))return true;
    return false;
  }
  function _hasSession(){ return !!_cookie('pb_session'); }

  var _fab=null, _shareModal=null, _emailModal=null;

  function _ensureFab(){
    /* Recreate if detached — Vue/Quasar can wipe DOM nodes during route transitions. */
    if(_fab && _fab.isConnected) return;
    _fab=document.createElement('div');
    _fab.id='pbSessionFab';
    /* Append to documentElement (not body) so Quasar's body transforms don't break position:fixed */
    _fab.style.cssText='position:fixed;right:18px;bottom:18px;z-index:2147483640;display:flex;flex-direction:column;gap:8px;align-items:flex-end;font-family:system-ui,-apple-system,sans-serif;pointer-events:auto;';
    var shareBtn=document.createElement('button');
    shareBtn.id='pbFabShare';
    shareBtn.textContent='\\uD83D\\uDD17 Share Semua';
    shareBtn.style.cssText='padding:11px 18px;border:none;border-radius:999px;background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;font-weight:700;font-size:14px;box-shadow:0 6px 20px rgba(124,58,237,0.45);cursor:pointer;';
    shareBtn.onclick=_openShare;
    var emailBtn=document.createElement('button');
    emailBtn.id='pbFabEmail';
    emailBtn.textContent='\\uD83D\\uDCE7 Email Semua';
    emailBtn.style.cssText='padding:11px 18px;border:none;border-radius:999px;background:rgba(20,20,40,0.92);color:#fff;font-weight:700;font-size:14px;box-shadow:0 6px 20px rgba(0,0,0,0.5);border:1px solid rgba(255,255,255,0.15);cursor:pointer;backdrop-filter:blur(8px);';
    emailBtn.onclick=_openEmail;
    _fab.appendChild(shareBtn);
    _fab.appendChild(emailBtn);
    (document.documentElement||document.body).appendChild(_fab);
  }
  function _toggleFab(){
    var show=_isGalleryRoute()&&_hasSession();
    if(show){
      _ensureFab();
      _fab.style.display='flex';
    } else if(_fab && _fab.isConnected){
      _fab.style.display='none';
    }
  }

  function _mkOverlay(){
    var o=document.createElement('div');
    o.style.cssText='position:fixed;inset:0;z-index:2147483641;background:rgba(0,0,0,0.85);display:flex;align-items:center;justify-content:center;padding:24px;';
    o.onclick=function(e){ if(e.target===o) o.remove(); };
    return o;
  }
  function _mountOverlay(o){
    (document.documentElement||document.body).appendChild(o);
  }
  function _mkBox(html){
    var b=document.createElement('div');
    b.style.cssText='background:#16162a;border:1px solid rgba(255,255,255,0.1);border-radius:20px;padding:28px 24px;max-width:380px;width:100%;text-align:center;color:#fff;font-family:system-ui,sans-serif;';
    b.innerHTML=html;
    return b;
  }

  /* ---------- Share modal ---------- */
  function _openShare(){
    if(_shareModal)_shareModal.remove();
    var token=_cookie('pb_session');
    if(!token) return;
    _shareModal=_mkOverlay();
    var box=_mkBox(
      '<h3 style="font-size:18px;font-weight:800;margin:0 0 8px 0;">🔗 Share Semua Foto</h3>'
      +'<p style="font-size:13px;color:rgba(255,255,255,0.55);margin:0 0 18px 0;line-height:1.5;">Scan QR di bawah pakai HP untuk download semua foto sesi ini sebagai ZIP.</p>'
      +'<div id="pbShareContent" style="padding:20px 0;color:rgba(255,255,255,0.5);font-size:14px;">⏳ Menyiapkan link…</div>'
      +'<button id="pbShareClose" style="width:100%;padding:11px;border:1px solid rgba(255,255,255,0.1);border-radius:12px;background:rgba(255,255,255,0.05);color:rgba(255,255,255,0.6);font-size:14px;cursor:pointer;">Tutup</button>'
    );
    _shareModal.appendChild(box);
    _mountOverlay(_shareModal);
    box.querySelector('#pbShareClose').onclick=function(){ _shareModal.remove(); };

    fetch('/api/session-gallery/share-link',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({session_token:token})
    }).then(function(r){
      if(r.status===401){throw new Error('Sesi telah berakhir.');}
      if(!r.ok){return r.json().then(function(j){throw new Error(j.detail||r.statusText);});}
      return r.json();
    }).then(function(d){
      var c=box.querySelector('#pbShareContent');
      c.innerHTML=
        '<div style="background:#fff;padding:12px;border-radius:14px;display:inline-block;margin-bottom:14px;"><img src="'+d.qr_image+'" style="display:block;width:220px;height:220px;" alt="QR"></div>'
        +'<div style="font-size:12px;color:rgba(255,255,255,0.4);margin-bottom:14px;">'+d.item_count+' file siap di-download</div>'
        +'<div style="display:flex;gap:6px;">'
        +  '<div style="flex:1;padding:9px 12px;border:1px solid rgba(255,255,255,0.1);border-radius:10px;background:rgba(255,255,255,0.04);color:rgba(255,255,255,0.7);font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-family:monospace;text-align:left;">'+d.download_url+'</div>'
        +  '<button id="pbShareCopy" style="padding:9px 14px;border:1px solid rgba(124,58,237,0.5);border-radius:10px;background:rgba(124,58,237,0.18);color:#a78bfa;font-size:12px;font-weight:700;cursor:pointer;flex-shrink:0;">Salin</button>'
        +'</div>';
      var btn=c.querySelector('#pbShareCopy');
      btn.onclick=function(){
        var done=function(){
          btn.textContent='✓ Tersalin';
          btn.style.background='rgba(52,211,153,0.18)'; btn.style.color='#34d399';
          btn.style.borderColor='rgba(52,211,153,0.5)';
          setTimeout(function(){
            btn.textContent='Salin';
            btn.style.background='rgba(124,58,237,0.18)'; btn.style.color='#a78bfa';
            btn.style.borderColor='rgba(124,58,237,0.5)';
          },2000);
        };
        if(navigator.clipboard&&navigator.clipboard.writeText){
          navigator.clipboard.writeText(d.download_url).then(done).catch(done);
        } else {
          var ta=document.createElement('textarea'); ta.value=d.download_url;
          ta.style.position='fixed';ta.style.opacity='0';
          document.body.appendChild(ta); ta.select();
          try{document.execCommand('copy');}catch(e){}
          document.body.removeChild(ta); done();
        }
      };
    }).catch(function(e){
      box.querySelector('#pbShareContent').innerHTML='<div style="color:#f87171;padding:20px 0;font-size:13px;">'+(e.message||'Gagal')+'</div>';
    });
  }

  /* ---------- Email modal ---------- */
  function _openEmail(){
    if(_emailModal)_emailModal.remove();
    var token=_cookie('pb_session');
    if(!token) return;
    _emailModal=_mkOverlay();
    var box=_mkBox(
      '<h3 style="font-size:18px;font-weight:800;margin:0 0 8px 0;">📧 Kirim Semua Foto</h3>'
      +'<p style="font-size:13px;color:rgba(255,255,255,0.55);margin:0 0 18px 0;line-height:1.5;">Sistem akan kirim email berisi link download ZIP semua foto sesi kamu.</p>'
      +'<input id="pbEmailInput" type="email" placeholder="email@kamu.com" style="width:100%;padding:12px 14px;border:1px solid rgba(255,255,255,0.15);border-radius:10px;background:rgba(255,255,255,0.06);color:#fff;font-size:15px;margin-bottom:14px;box-sizing:border-box;">'
      +'<div id="pbEmailStatus" style="font-size:13px;min-height:20px;margin-bottom:12px;"></div>'
      +'<button id="pbEmailSend" style="width:100%;padding:13px;border:none;border-radius:12px;background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;font-size:15px;font-weight:700;cursor:pointer;margin-bottom:10px;">Kirim Link Download</button>'
      +'<button id="pbEmailClose" style="width:100%;padding:11px;border:1px solid rgba(255,255,255,0.1);border-radius:12px;background:rgba(255,255,255,0.05);color:rgba(255,255,255,0.5);font-size:14px;cursor:pointer;">Tutup</button>'
    );
    _emailModal.appendChild(box);
    _mountOverlay(_emailModal);
    setTimeout(function(){ box.querySelector('#pbEmailInput').focus(); },80);
    box.querySelector('#pbEmailClose').onclick=function(){ _emailModal.remove(); };
    box.querySelector('#pbEmailSend').onclick=function(){
      var inp=box.querySelector('#pbEmailInput');
      var st=box.querySelector('#pbEmailStatus');
      var btn=box.querySelector('#pbEmailSend');
      var email=(inp.value||'').trim();
      if(!email||email.indexOf('@')<0){
        st.style.color='#f87171'; st.textContent='Masukkan email yang valid.'; return;
      }
      btn.disabled=true; btn.textContent='Mengirim…'; st.textContent=''; st.style.color='';
      fetch('/api/session-gallery/email',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({session_token:token,email:email})
      }).then(function(r){
        if(r.status===401){throw new Error('Sesi telah berakhir.');}
        if(!r.ok){return r.json().then(function(j){throw new Error(j.detail||r.statusText);});}
        return r.json();
      }).then(function(){
        st.style.color='#34d399'; st.textContent='✅ Link download sudah dikirim ke '+email;
        btn.textContent='Terkirim!';
      }).catch(function(e){
        st.style.color='#f87171'; st.textContent='Gagal: '+(e.message||'unknown');
        btn.disabled=false; btn.textContent='Kirim Link Download';
      });
    };
  }

  /* ---------- Boot ---------- */
  function _boot(){
    _toggleFab();
    window.addEventListener('hashchange', _toggleFab);
    window.addEventListener('popstate', _toggleFab);
    /* SPA pushState navigation does not fire popstate — patch it */
    var _ps=history.pushState;
    history.pushState=function(){
      var r=_ps.apply(this,arguments);
      try{ _toggleFab(); }catch(e){}
      return r;
    };
    /* Re-check periodically in case of late mount or routing libraries that bypass our hooks */
    setInterval(_toggleFab, 1500);
    document.addEventListener('keydown', function(e){
      if(e.key==='Escape'){
        if(_shareModal&&_shareModal.parentNode)_shareModal.remove();
        if(_emailModal&&_emailModal.parentNode)_emailModal.remove();
      }
    });
  }
  if(document.body)_boot();
  else document.addEventListener('DOMContentLoaded',_boot);
})();
</script>"""


_TOOLS_QUICKLINKS_SCRIPT = """<script>
(function(){
  var _TOOLS = [
    {label:'📊 Analytics',       href:'/analytics'},
    {label:'🎫 Event Mode',      href:'/event-mode'},
    {label:'🎨 Layout Editor',   href:'/layout-editor'},
    {label:'👥 Group Manager',   href:'/group-manager'},
    {label:'🎟️ Voucher',         href:'/voucher-admin'},
    {label:'🔧 General Settings', href:'/general-settings'},
    {label:'🖥️ UI Settings',     href:'/ui-settings'},
    {label:'🖼️ Cards',           href:'/card-editor'},
    {label:'📤 Share Settings',  href:'/share-settings'},
    {label:'🖨️ Printer Setup',   href:'/printer-setup'},
    {label:'📷 Camera Settings', href:'/camera-settings'},
    {label:'⚙️ Processing',      href:'/processing-settings'},
    {label:'🔭 Super Zoom',       href:'/superzoom-settings'},
    {label:'🖼️ Gallery (Admin)', href:'/gallery?admin=1'},
    {label:'🌐 Online Gallery',  href:'/online-gallery'},
    {label:'🔐 Admin',           href:'/admin'},
  ];
  function _build(){
    if(document.getElementById('_pb_ql_wrap')) return;
    var wrap=document.createElement('div');
    wrap.id='_pb_ql_wrap';
    wrap.style.cssText='position:fixed;bottom:18px;right:18px;z-index:99999;font-family:system-ui,sans-serif;';

    var panel=document.createElement('div');
    panel.style.cssText='display:none;background:#1e293b;border:1px solid #334155;border-radius:12px;padding:8px 0;margin-bottom:8px;min-width:190px;box-shadow:0 8px 24px rgba(0,0,0,.6);';

    var hdr=document.createElement('div');
    hdr.style.cssText='font-size:10px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:.06em;padding:5px 13px 9px;border-bottom:1px solid #334155;margin-bottom:3px;';
    hdr.textContent='Quick Links';
    panel.appendChild(hdr);

    _TOOLS.forEach(function(t){
      var a=document.createElement('a');
      a.href=t.href; a.target='_blank';
      a.style.cssText='display:block;padding:7px 13px;font-size:13px;color:#e2e8f0;text-decoration:none;transition:background .1s;';
      a.textContent=t.label;
      a.onmouseenter=function(){a.style.background='#334155';};
      a.onmouseleave=function(){a.style.background='';};
      panel.appendChild(a);
    });

    var btn=document.createElement('button');
    btn.textContent='🔧 Tools';
    btn.style.cssText='background:rgba(30,41,59,.85);backdrop-filter:blur(6px);border:1px solid #475569;border-radius:10px;color:#e2e8f0;padding:8px 15px;font-size:13px;font-weight:600;cursor:pointer;box-shadow:0 4px 12px rgba(0,0,0,.5);transition:background .15s;display:block;width:100%;';
    btn.onmouseenter=function(){btn.style.background='rgba(51,65,85,.95)';};
    btn.onmouseleave=function(){btn.style.background='rgba(30,41,59,.85)';};
    btn.onclick=function(e){e.stopPropagation();panel.style.display=panel.style.display==='none'?'block':'none';};

    document.addEventListener('click',function(e){if(!wrap.contains(e.target))panel.style.display='none';});

    wrap.appendChild(panel);
    wrap.appendChild(btn);
    document.body.appendChild(wrap);
  }
  if(document.body)_build();
  else document.addEventListener('DOMContentLoaded',_build);
})();
</script>"""

_ADMIN_LOGOUT_REDIRECT_SCRIPT = """<script>
(function(){
  /* Quasar's logout handler calls router.push("/") which changes the hash to
     #/ via history.pushState — this may not reliably fire hashchange.
     Strategy: patch history.pushState/replaceState to catch the navigation,
     AND use a hashchange listener as belt-and-suspenders.
     Give Quasar 1.5s to finish initializing before we start watching. */
  var _ready = false;
  setTimeout(function(){ _ready = true; }, 1500);

  function _check(){
    if(!_ready) return;
    var h = window.location.hash;
    if(h === '#/' || h === '#' || h === ''){
      window.location.replace('/');
    }
  }

  /* Patch history API */
  var _origPush    = history.pushState.bind(history);
  var _origReplace = history.replaceState.bind(history);
  history.pushState = function(st, title, url){
    _origPush(st, title, url);
    setTimeout(_check, 0);
  };
  history.replaceState = function(st, title, url){
    _origReplace(st, title, url);
    setTimeout(_check, 0);
  };

  /* hashchange fallback */
  window.addEventListener('hashchange', _check);
  window.addEventListener('popstate',   _check);

})();
</script>"""


@static_router.get("/admin")
@static_router.get("/admin/{rest_of_path:path}")
def admin_page():
    """Serve admin panel — always accessible regardless of session state."""
    html = _SPA_INDEX.read_text(encoding="utf-8")
    html = html.replace("</body>", _ADMIN_LOGOUT_REDIRECT_SCRIPT + _TOOLS_QUICKLINKS_SCRIPT + "</body>", 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})


@static_router.get("/layout-editor")
def layout_editor():
    """Serve visual layout editor — inject server-side bypass when admin password is disabled."""
    from ..appconfig import appconfig

    html = _LAYOUT_EDITOR_INDEX.read_text(encoding="utf-8")

    if not appconfig.common.admin_password_enabled:
        # Password disabled — pre-set bypass token so JS skips the login screen immediately.
        inject = '<script>sessionStorage.setItem("pb_admin_token","__bypass__");</script>'
    else:
        # Password enabled — clear any stale bypass token so login is required.
        inject = '<script>if(sessionStorage.getItem("pb_admin_token")==="__bypass__")sessionStorage.removeItem("pb_admin_token");</script>'

    html = html.replace("</head>", inject + "</head>", 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})


@static_router.get("/flipbook_learn")
def flipbook_learn():
    """Serve flipbook feature learn/preview page."""
    return FileResponse(path=_FLIPBOOK_LEARN_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/hologram_learn")
def hologram_learn():
    """Serve hologram feature learn/preview page."""
    return FileResponse(path=_HOLOGRAM_LEARN_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/ui-settings")
def ui_settings_page():
    """Visual UI settings editor with live preview."""
    return FileResponse(path=_UI_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/card-editor")
def card_editor_page():
    """Feature card image editor — upload custom cover images per card."""
    return FileResponse(path=_CARD_EDITOR_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/printer-setup")
def printer_setup_page():
    """Printer setup page — configure printers and open preferences dialog."""
    return FileResponse(path=_PRINTER_SETUP_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/general-settings")
def general_settings_page():
    """General settings — admin password, logging, system."""
    return FileResponse(path=_GENERAL_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/gallery")
def gallery_page():
    """Standalone gallery page with filter, sort, reprint and reshare."""
    return FileResponse(path=_GALLERY_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/voucher-admin")
def voucher_admin():
    """Voucher management UI — for operators to create and manage discount vouchers."""
    return FileResponse(path=_VOUCHER_ADMIN_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/online-gallery")
def online_gallery_admin():
    """Online Gallery (R2 session ZIP) admin settings page."""
    return FileResponse(path=_ONLINE_GALLERY_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/camera-settings")
def camera_settings():
    """Camera backend configuration page."""
    return FileResponse(path=_CAMERA_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/processing-settings")
def processing_settings():
    """Post-processing configuration page per action."""
    return FileResponse(path=_PROCESSING_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/superzoom-settings")
def superzoom_settings_page():
    """Superzoom settings — visual drag config for wide/tele zoom region."""
    return FileResponse(path=_SUPERZOOM_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/superzoom-booth")
def superzoom_booth_page():
    """Superzoom booth — simple operator UI to trigger capture, view MP4, and share."""
    return FileResponse(path=_SUPERZOOM_BOOTH_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/ar/{item_id}")
def ar_experience_page(item_id: UUID, request: Request):
    """AR living-print experience — scan print QR to see the photo come alive."""
    # item_id is validated as UUID by FastAPI (invalid → 422), so its str form is safe to
    # splice. The Host header is attacker-controllable, so escape it before it lands in HTML.
    safe_host = html_lib.escape(request.headers.get("host", "localhost"), quote=True)
    html = _AR_EXPERIENCE_INDEX.read_text(encoding="utf-8")
    html = html.replace("__ITEM_ID__", str(item_id)).replace("__HOST__", safe_host)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@static_router.get("/ar-assets/jsqr.min.js")
def ar_jsqr_lib():
    """jsQR bundled locally so AR works when the visitor's phone has no internet."""
    return FileResponse(
        path=_AR_EXPERIENCE_INDEX.parent / "jsQR.min.js",
        media_type="application/javascript",
        headers={"Cache-Control": "max-age=86400"},
    )


@static_router.get("/group-manager")
def group_manager():
    """Frame group / category management UI."""
    return FileResponse(path=_GROUP_MANAGER_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/share-settings")
def share_settings_page():
    """Email & share button visibility configuration UI."""
    return FileResponse(path=_SHARE_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/event-mode")
def event_mode_page():
    """Event Mode & payment mode picker — choose between Event/Duration/Per Print."""
    return FileResponse(path=_EVENT_MODE_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/analytics")
def analytics_page():
    """Analytics dashboard — revenue, popular frames, capture stats."""
    return FileResponse(path=_ANALYTICS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/filter-lab")
def filter_lab_page():
    """Filter Lab — interactive B&W filter testing (bitmap, halftone, ASCII dither)."""
    return FileResponse(path=_FILTER_LAB_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/gate")
def gate(request: Request):
    """Serve payment gate page directly."""
    from ..appconfig import appconfig
    from ..services.session_service import session_service

    if appconfig.misc.event_mode or not (appconfig.xendit.enabled and appconfig.xendit.session_payment_enabled):
        return FileResponse(path=_SPA_INDEX, headers={"Cache-Control": "no-cache"})

    session_token = request.cookies.get("pb_session", "")
    if session_service.is_valid(session_token):
        remaining = session_service.get_remaining_seconds(session_token)
        return _serve_spa_with_timer(remaining)

    return FileResponse(path=_GATE_INDEX, headers={"Cache-Control": "no-store"})


def _serve_spa_with_timer(remaining_seconds: int) -> HTMLResponse:
    from ..appconfig import appconfig

    html = _SPA_INDEX.read_text(encoding="utf-8")

    cfg = appconfig.xendit
    warn_at = 120  # show warning popup when this many seconds remain
    unit_mins = cfg.payment_unit_minutes or 0
    unit_price = cfg.payment_unit_price or 0
    dev_bypass = "true" if cfg.dev_bypass_payment else "false"

    timer_script = f"""<script>
(function(){{
  var timeLeft={remaining_seconds};
  var WARN_AT={warn_at};
  var UNIT_MINS={unit_mins};
  var UNIT_PRICE={unit_price};
  var DEV_BYPASS={dev_bypass};
  var warnShown=false;
  var extendPollTimer=null;
  var qty=1;

  /* ── helpers ── */
  function fmt(s){{var m=Math.floor(s/60),ss=s%60;return m+':'+(ss<10?'0':'')+ss;}}
  function fmtRp(p){{return 'Rp\\u00a0'+Number(p).toLocaleString('id-ID');}}
  function stopExtendPoll(){{if(extendPollTimer){{clearInterval(extendPollTimer);extendPollTimer=null;}}}}

  /* ── timer bar ── */
  function mkTimerBar(){{
    var wrap=document.createElement('div');
    wrap.id='__pb_wrap__';
    wrap.style.cssText='position:fixed;top:14px;right:14px;z-index:2147483640;display:flex;align-items:center;gap:8px;';
    var d=document.createElement('div');
    d.id='__pb_timer__';
    d.style.cssText='background:rgba(0,0,0,0.72);color:#fff;padding:8px 20px;border-radius:24px;'
      +'font-family:monospace;font-size:15px;font-weight:700;letter-spacing:1px;'
      +'backdrop-filter:blur(12px);box-shadow:0 2px 16px rgba(0,0,0,0.45);cursor:default;user-select:none;';
    var extBtn=document.createElement('button');
    extBtn.title='Tambah Waktu';
    extBtn.textContent='\\u23f1 +';
    extBtn.onclick=openExtendPopup;
    extBtn.style.cssText='background:rgba(124,58,237,0.75);color:#fff;border:none;padding:8px 14px;'
      +'border-radius:24px;font-size:13px;font-weight:700;cursor:pointer;'
      +'backdrop-filter:blur(12px);box-shadow:0 2px 16px rgba(0,0,0,0.45);transition:background 0.15s;';
    extBtn.onmouseenter=function(){{extBtn.style.background='rgba(124,58,237,1)';}};
    extBtn.onmouseleave=function(){{extBtn.style.background='rgba(124,58,237,0.75)';}};
    var endBtn=document.createElement('button');
    endBtn.textContent='\\u2715 End';
    endBtn.onclick=endSession;
    endBtn.style.cssText='background:rgba(200,30,30,0.75);color:#fff;border:none;padding:8px 14px;'
      +'border-radius:24px;font-size:13px;font-weight:700;cursor:pointer;'
      +'backdrop-filter:blur(12px);box-shadow:0 2px 16px rgba(0,0,0,0.45);transition:background 0.15s;';
    endBtn.onmouseenter=function(){{endBtn.style.background='rgba(200,30,30,1)';}};
    endBtn.onmouseleave=function(){{endBtn.style.background='rgba(200,30,30,0.75)';}};
    wrap.appendChild(d);
    wrap.appendChild(extBtn);
    wrap.appendChild(endBtn);
    /* Append to <html> (documentElement) instead of <body> so that any
       transform/will-change on <body> added by Quasar CSS does not create a
       new stacking context that breaks position:fixed children. */
    (document.documentElement||document.body).appendChild(wrap);
    return d;
  }}

  /* ── warning popup ── */
  function mkWarnPopup(){{
    var overlay=document.createElement('div');
    overlay.id='__pb_warn__';
    overlay.style.cssText='position:fixed;inset:0;z-index:2147483641;'
      +'background:rgba(0,0,0,0.82);display:flex;align-items:center;justify-content:center;padding:20px;'
      +'animation:__pbFadeIn 0.25s ease;';

    var box=document.createElement('div');
    box.style.cssText='background:#16162a;border:1px solid rgba(255,255,255,0.1);border-radius:28px;'
      +'padding:36px 32px 32px;width:100%;max-width:380px;text-align:center;'
      +'box-shadow:0 24px 80px rgba(0,0,0,0.7);animation:__pbSlideUp 0.25s ease;';

    box.innerHTML=
      '<div style="font-size:52px;margin-bottom:12px;">\\u23f0</div>'
      +'<div style="font-size:22px;font-weight:900;color:#fff;margin-bottom:8px;">Sesi Hampir Berakhir!</div>'
      +'<div id="__pb_warn_sub__" style="font-size:14px;color:rgba(255,255,255,0.5);margin-bottom:24px;">'
      +'Sisa waktu: <span id="__pb_warn_time__" style="color:#f87171;font-weight:700;font-family:monospace;">–</span>'
      +'</div>'
      +_mkDurSelector()
      +'<div id="__pb_qr_area__" style="display:none;margin-bottom:16px;">'
      +'<div style="background:#fff;border-radius:12px;padding:12px;display:inline-block;margin-bottom:8px;">'
      +'<img id="__pb_qr_img__" src="" alt="QR" style="display:block;width:170px;height:170px;border-radius:6px;"/>'
      +'</div>'
      +'<div style="font-size:11px;color:rgba(255,255,255,0.35);margin-bottom:6px;">Scan dengan GoPay, OVO, DANA, BCA Mobile</div>'
      +'<div id="__pb_qr_status__" style="font-size:13px;font-weight:600;color:rgba(255,255,255,0.55);">'
      +'<span class="__pb_spin__"></span>Menunggu pembayaran...</div>'
      +'</div>'
      +'<button id="__pb_pay_btn__" style="width:100%;padding:15px;border:none;border-radius:14px;'
      +'font-size:16px;font-weight:700;cursor:pointer;'
      +'background:linear-gradient(135deg,#7c3aed,#2563eb);color:#fff;'
      +'box-shadow:0 4px 18px rgba(124,58,237,0.4);transition:opacity 0.15s;margin-bottom:8px;">'
      +'Tambah Sesi &rarr;</button>'
      +(DEV_BYPASS?'<button id="__pb_bypass_btn__" style="width:100%;padding:11px;border:1px solid rgba(255,165,0,0.45);'
      +'border-radius:12px;font-size:13px;font-weight:700;background:rgba(255,165,0,0.08);color:#fbbf24;'
      +'cursor:pointer;transition:background 0.15s;margin-bottom:8px;">'
      +'\\u26a1 Bypass Tambah Sesi (Dev)</button>':'')
      +'<button id="__pb_later_btn__" style="width:100%;padding:10px;border:1px solid rgba(255,255,255,0.12);'
      +'border-radius:12px;font-size:13px;color:rgba(255,255,255,0.4);background:none;cursor:pointer;">Nanti saja</button>';

    overlay.appendChild(box);
    document.body.appendChild(overlay);
    _wireWarnPopup();
  }}

  function _mkDurSelector(){{
    if(!(UNIT_MINS>0&&UNIT_PRICE>0))return(
      '<div style="font-size:28px;font-weight:900;background:linear-gradient(135deg,#a78bfa,#60a5fa);'
      +'-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;'
      +'margin-bottom:4px;" id="__pb_price_fix__">'+fmtRp(0)+'</div>'
      +'<div style="font-size:12px;color:rgba(255,255,255,0.35);margin-bottom:18px;" id="__pb_dur_hint__"></div>'
    );
    return(
      '<div style="display:flex;align-items:center;justify-content:center;gap:14px;margin-bottom:6px;">'
      +'<button id="__pb_minus__" style="width:36px;height:36px;border-radius:50%;border:1.5px solid rgba(255,255,255,0.15);'
      +'background:rgba(255,255,255,0.07);color:#fff;font-size:20px;cursor:pointer;">\\u2212</button>'
      +'<div style="text-align:center;">'
      +'<div id="__pb_dur_val__" style="font-size:34px;font-weight:900;color:#a78bfa;line-height:1;">'+UNIT_MINS+'</div>'
      +'<div style="font-size:11px;color:rgba(255,255,255,0.4);">menit</div>'
      +'</div>'
      +'<button id="__pb_plus__" style="width:36px;height:36px;border-radius:50%;border:1.5px solid rgba(255,255,255,0.15);'
      +'background:rgba(255,255,255,0.07);color:#fff;font-size:20px;cursor:pointer;">+</button>'
      +'</div>'
      +'<div id="__pb_dur_total__" style="font-size:22px;font-weight:800;color:#fff;margin-bottom:2px;">'+fmtRp(UNIT_PRICE)+'</div>'
      +'<div id="__pb_dur_hint__" style="font-size:11px;color:rgba(255,255,255,0.35);margin-bottom:16px;">'
      +'1 \\u00d7 '+fmtRp(UNIT_PRICE)+' per '+UNIT_MINS+' mnt</div>'
    );
  }}

  function _wireWarnPopup(){{
    _updateDurDisplay();
    var payBtn=document.getElementById('__pb_pay_btn__');
    var laterBtn=document.getElementById('__pb_later_btn__');
    var bypassBtn=document.getElementById('__pb_bypass_btn__');
    var minusBtn=document.getElementById('__pb_minus__');
    var plusBtn=document.getElementById('__pb_plus__');
    if(minusBtn)minusBtn.onclick=function(){{if(qty>1){{qty--;_updateDurDisplay();}}}};
    if(plusBtn)plusBtn.onclick=function(){{if(qty<30){{qty++;_updateDurDisplay();}}}};
    if(payBtn)payBtn.onclick=doExtendPay;
    if(bypassBtn)bypassBtn.onclick=doExtendBypass;
    if(laterBtn)laterBtn.onclick=function(){{
      var w=document.getElementById('__pb_warn__');
      if(w)w.remove();
      /* Keep warnShown=true so the popup doesn't re-appear every second.
         It will be reset to false only after a successful extension. */
    }};
  }}

  function _updateDurDisplay(){{
    if(!(UNIT_MINS>0&&UNIT_PRICE>0))return;
    var totalMins=UNIT_MINS*qty, totalPrice=UNIT_PRICE*qty;
    var valEl=document.getElementById('__pb_dur_val__');
    var totEl=document.getElementById('__pb_dur_total__');
    var hintEl=document.getElementById('__pb_dur_hint__');
    if(valEl)valEl.textContent=totalMins;
    if(totEl)totEl.textContent=fmtRp(totalPrice);
    if(hintEl)hintEl.textContent=qty+' \\u00d7 '+fmtRp(UNIT_PRICE)+' per '+UNIT_MINS+' mnt';
    var payBtn=document.getElementById('__pb_pay_btn__');
    if(payBtn&&!payBtn.disabled)payBtn.textContent='Tambah '+totalMins+' menit \\u2192';
  }}

  /* ── extend via QRIS ── */
  async function doExtendPay(){{
    var payBtn=document.getElementById('__pb_pay_btn__');
    var bypassBtn=document.getElementById('__pb_bypass_btn__');
    payBtn.disabled=true;
    payBtn.innerHTML='<span class="__pb_spin__"></span>Membuat QR...';
    if(bypassBtn)bypassBtn.disabled=true;
    try{{
      var url='/payment/session/extend-create?quantity='+qty;
      var res=await fetch(url,{{method:'POST'}});
      if(!res.ok){{var b=await res.json().catch(function(){{return{{}}}});throw new Error(b.detail||'HTTP '+res.status);}}
      var data=await res.json();
      document.getElementById('__pb_qr_img__').src=data.qr_image;
      document.getElementById('__pb_qr_area__').style.display='block';
      if(document.getElementById('__pb_dur_val__'))document.getElementById('__pb_dur_val__').closest('div').parentElement.style.display='none';
      payBtn.style.display='none';
      extendPollTimer=setInterval(async function(){{
        try{{
          var sr=await fetch('/payment/session/extend-status/'+data.extend_payment_id);
          if(!sr.ok)return;
          var sd=await sr.json();
          if(sd.status==='paid'){{
            stopExtendPoll();
            onExtendSuccess(sd.remaining_seconds);
          }}
        }}catch(e){{}}
      }},3000);
    }}catch(err){{
      payBtn.disabled=false;
      payBtn.textContent='Tambah Sesi \\u2192';
      if(bypassBtn)bypassBtn.disabled=false;
      var st=document.getElementById('__pb_qr_status__');
      if(st){{st.style.color='#f87171';st.textContent='Gagal: '+err.message;document.getElementById('__pb_qr_area__').style.display='block';}}
    }}
  }}

  async function doExtendBypass(){{
    var bypassBtn=document.getElementById('__pb_bypass_btn__');
    var payBtn=document.getElementById('__pb_pay_btn__');
    if(bypassBtn)bypassBtn.disabled=true;
    if(payBtn)payBtn.disabled=true;
    try{{
      var res=await fetch('/payment/session/extend-bypass?quantity='+qty,{{method:'POST'}});
      if(!res.ok){{var b=await res.json().catch(function(){{return{{}}}});throw new Error(b.detail||'HTTP '+res.status);}}
      var data=await res.json();
      onExtendSuccess(data.remaining_seconds);
    }}catch(err){{
      if(bypassBtn){{bypassBtn.disabled=false;bypassBtn.textContent='\\u26a1 Bypass Tambah Sesi (Dev)';}}
      if(payBtn){{payBtn.disabled=false;payBtn.textContent='Tambah Sesi \\u2192';}}
    }}
  }}

  function _getCookie(name){{
    var m=document.cookie.match('(?:^|;)\\s*'+name+'=([^;]*)');
    return m?decodeURIComponent(m[1]):'';
  }}

  function onExtendSuccess(newRemaining){{
    stopExtendPoll();
    timeLeft=newRemaining;
    warnShown=false;  /* allow warning to reappear when new period nears expiry */
    qty=1;
    /* Refresh cookie max-age so it stays alive for the extended duration */
    var tok=_getCookie('pb_session');
    if(tok){{
      document.cookie='pb_session='+tok+';path=/;max-age='+newRemaining+';SameSite=Lax';
    }}
    var w=document.getElementById('__pb_warn__');
    if(w){{
      w.innerHTML='<div style="background:#16162a;border:1px solid rgba(255,255,255,0.1);border-radius:28px;'
        +'padding:40px 32px;text-align:center;max-width:360px;width:100%;box-shadow:0 24px 80px rgba(0,0,0,0.7);">'
        +'<div style="font-size:52px;margin-bottom:12px;">\\u2705</div>'
        +'<div style="font-size:22px;font-weight:900;color:#4ade80;margin-bottom:8px;">Sesi Diperpanjang!</div>'
        +'<div style="font-size:14px;color:rgba(255,255,255,0.5);">Waktu tersisa: <strong style="color:#fff;">'+fmt(newRemaining)+'</strong></div>'
        +'</div>';
      setTimeout(function(){{if(w.parentNode)w.remove();}},2200);
    }}
    var timerEl=document.getElementById('__pb_timer__');
    if(timerEl)timerEl.style.background='rgba(0,0,0,0.72)';
  }}

  /* ── manual extend popup trigger ── */
  function openExtendPopup(){{
    if(document.getElementById('__pb_warn__'))return;
    warnShown=true;
    mkWarnPopup();
  }}

  /* ── end session ── */
  function endSession(){{
    if(document.getElementById('__pb_end__'))return;

    var overlay=document.createElement('div');
    overlay.id='__pb_end__';
    overlay.style.cssText='position:fixed;inset:0;z-index:2147483641;'
      +'background:rgba(0,0,0,0.82);display:flex;align-items:center;justify-content:center;padding:20px;'
      +'animation:__pbFadeIn 0.25s ease;';

    var box=document.createElement('div');
    box.style.cssText='background:#16162a;border:1px solid rgba(255,255,255,0.1);border-radius:28px;'
      +'padding:36px 32px 32px;width:100%;max-width:380px;text-align:center;'
      +'box-shadow:0 24px 80px rgba(0,0,0,0.7);animation:__pbSlideUp 0.25s ease;';

    box.innerHTML=
      '<div style="font-size:52px;margin-bottom:12px;">\\uD83D\\uDC4B</div>'
      +'<div style="font-size:22px;font-weight:900;color:#fff;margin-bottom:8px;">Akhiri Sesi?</div>'
      +'<div style="font-size:14px;color:rgba(255,255,255,0.55);margin-bottom:8px;line-height:1.5;">'
      +'Sesi akan langsung berakhir dan kamu perlu membayar lagi untuk sesi baru.'
      +'</div>'
      +'<div style="font-size:12px;color:rgba(248,113,113,0.85);margin-bottom:24px;line-height:1.5;">'
      +'\\u26a0\\ufe0f Foto-foto sesi ini akan tetap bisa kamu akses sebelum sesi expired. Pastikan sudah Email/Share dulu kalau perlu.'
      +'</div>'
      +'<button id="__pb_end_yes__" style="width:100%;padding:15px;border:none;border-radius:14px;'
      +'font-size:16px;font-weight:700;cursor:pointer;'
      +'background:linear-gradient(135deg,#ef4444,#dc2626);color:#fff;'
      +'box-shadow:0 4px 18px rgba(239,68,68,0.4);transition:opacity 0.15s;margin-bottom:8px;">'
      +'Ya, Akhiri Sesi</button>'
      +'<button id="__pb_end_no__" style="width:100%;padding:11px;border:1px solid rgba(255,255,255,0.12);'
      +'border-radius:12px;font-size:13px;color:rgba(255,255,255,0.5);background:none;cursor:pointer;">'
      +'Batal</button>';

    overlay.appendChild(box);
    document.body.appendChild(overlay);

    function _close(){{
      if(overlay&&overlay.parentNode)overlay.parentNode.removeChild(overlay);
      document.removeEventListener('keydown',_onEsc);
    }}
    function _onEsc(e){{ if(e.key==='Escape')_close(); }}
    document.addEventListener('keydown',_onEsc);

    overlay.addEventListener('click',function(e){{ if(e.target===overlay)_close(); }});
    box.querySelector('#__pb_end_no__').onclick=_close;
    box.querySelector('#__pb_end_yes__').onclick=function(){{
      var btn=box.querySelector('#__pb_end_yes__');
      btn.disabled=true; btn.style.opacity='0.6'; btn.textContent='Mengakhiri\\u2026';
      /* Server-side: abort any running job + invalidate token. Without this,
         a quick "End → New session" cycle while in photo-preview replays the
         old workflow state via SSE into the fresh session. */
      var _done=function(){{
        document.cookie='pb_session=;path=/;max-age=0';
        location.replace('/');
      }};
      try{{
        fetch('/payment/session/end',{{method:'POST',credentials:'include'}})
          .then(_done).catch(_done);
        /* Safety net: if the fetch hangs (e.g. server slow to abort), still
           redirect after 2.5s so the user is never stuck on the popup. */
        setTimeout(_done,2500);
      }}catch(e){{ _done(); }}
    }};
  }}

  /* ── CSS keyframes (injected once) ── */
  (function(){{
    var s=document.createElement('style');
    s.textContent='@keyframes __pbFadeIn{{from{{opacity:0}}to{{opacity:1}}}}'
      +'@keyframes __pbSlideUp{{from{{opacity:0;transform:translateY(16px)}}to{{opacity:1;transform:translateY(0)}}}}'
      +'.__pb_spin__{{display:inline-block;width:12px;height:12px;border:2px solid rgba(255,255,255,0.2);'
      +'border-top-color:#a78bfa;border-radius:50%;animation:__pbSpin 0.9s linear infinite;vertical-align:middle;margin-right:5px;}}'
      +'@keyframes __pbSpin{{to{{transform:rotate(360deg)}}}}';
    document.head.appendChild(s);
  }})();

  /* ── main loop ── */
  var _pbInited=false;
  function _pbInit(){{
    if(_pbInited)return;
    _pbInited=true;
    var el=mkTimerBar();
    el.textContent='\\u23f1 '+fmt(timeLeft);
    var iv=setInterval(function(){{
      timeLeft--;
      if(timeLeft<=0){{
        clearInterval(iv);
        stopExtendPoll();
        var _expDone=function(){{
          document.cookie='pb_session=;path=/;max-age=0';
          location.replace('/');
        }};
        try{{
          fetch('/payment/session/end',{{method:'POST',credentials:'include'}})
            .then(_expDone).catch(_expDone);
          setTimeout(_expDone,2500);
        }}catch(e){{ _expDone(); }}
        return;
      }}
      /* Re-grab element each tick — guard against it being removed */
      var timerEl=document.getElementById('__pb_timer__');
      if(!timerEl){{
        var wrap=document.getElementById('__pb_wrap__');
        if(!wrap){{el=mkTimerBar();timerEl=document.getElementById('__pb_timer__');}}
        else{{timerEl=wrap.querySelector('div');}}
      }}
      if(timerEl)timerEl.textContent='\\u23f1 '+fmt(timeLeft);
      var urgent=timeLeft<=60;
      var bg=urgent?'rgba(180,20,20,0.92)':(UNIT_MINS>0&&UNIT_PRICE>0&&timeLeft<=WARN_AT?'rgba(200,100,0,0.88)':'rgba(0,0,0,0.72)');
      if(timerEl)timerEl.style.background=bg;
      /* Show warning popup once when reaching WARN_AT */
      if(!warnShown&&timeLeft<=WARN_AT&&timeLeft>0){{
        warnShown=true;
        mkWarnPopup();
      }}
      /* Update remaining time inside popup if open */
      var wt=document.getElementById('__pb_warn_time__');
      if(wt)wt.textContent=fmt(timeLeft);
    }},1000);
  }}
  /* Try multiple init strategies — whichever fires first wins */
  if(document.readyState==='complete'){{setTimeout(_pbInit,50);}}
  document.addEventListener('DOMContentLoaded',function(){{setTimeout(_pbInit,100);}});
  window.addEventListener('load',function(){{setTimeout(_pbInit,50);}});
}})();
</script>"""

    if appconfig.xendit.print_payment_enabled:
        _print_pay_script = _make_print_payment_script(appconfig.xendit.print_price_per_copy, 1, appconfig.xendit.dev_bypass_payment)
    else:
        _print_pay_script = _make_print_confirm_script(1)
    html = html.replace("</body>", _ITEMPRESENTER_CSS + _FRAME_SELECTOR_SCRIPT + _TUTORIAL_SCRIPT + timer_script + _QR_BUTTON_SCRIPT + _RESULT_THUMBS_SCRIPT + _print_pay_script + _AI_BUTTON_SCRIPT + _MULTIANGLE_BUTTON_SCRIPT + _SUPERZOOM_BUTTON_SCRIPT + _AR_BUTTON_SCRIPT + _SESSION_SHARE_SCRIPT + "</body>", 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})
