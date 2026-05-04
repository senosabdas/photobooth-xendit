import logging
from pathlib import Path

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
_GROUP_MANAGER_INDEX = _WEB_PATH / "group-manager" / "index.html"
_SHARE_SETTINGS_INDEX = _WEB_PATH / "share-settings" / "index.html"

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
</script>"""

_FRAME_SELECTOR_SCRIPT = """<script>
(function(){
  // Capture originals before any wrapping
  var _xo=XMLHttpRequest.prototype.open;
  var _xs=XMLHttpRequest.prototype.send;
  var _of=(typeof window.fetch==='function')?window.fetch:null;
  var _cache={};
  var _modalOpen=false;
  var _actionRe=/\/api\/actions\/(image|collage)\/0(\?.*)?$/;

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

  function _makeSvg(slots,cw,ch){
    if(!slots||!slots.length)return null;
    var scale=Math.min(100/cw,100/ch);
    var rects=slots.map(function(s){
      var x=(s.pos_x*scale).toFixed(1),y=(s.pos_y*scale).toFixed(1);
      var w=(s.width*scale).toFixed(1),h=(s.height*scale).toFixed(1);
      var fill=s.predefined_image?'rgba(255,255,255,0.08)':'rgba(124,58,237,0.35)';
      var stroke=s.predefined_image?'rgba(255,255,255,0.15)':'rgba(167,139,250,0.8)';
      return '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h
        +'" rx="2" fill="'+fill+'" stroke="'+stroke+'" stroke-width="1.5"/>';
    }).join('');
    var sw=(cw*scale).toFixed(1),sh=(ch*scale).toFixed(1);
    return '<svg viewBox="0 0 '+sw+' '+sh+'" xmlns="http://www.w3.org/2000/svg" '
      +'style="width:100%;height:100%;border-radius:8px;background:rgba(0,0,0,0.3)">'+rects+'</svg>';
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
    var svgHtml=actionType==='collage'&&opt.slots&&opt.slots.length
      ?_makeSvg(opt.slots,opt.canvas_width||1920,opt.canvas_height||1080):null;
    if(svgHtml){thumb.innerHTML=svgHtml;}
    else{
      var ic=document.createElement('div');
      ic.style.cssText='position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:34px;';
      ic.textContent=actionType==='collage'?'\\uD83D\\uDDBC\\uFE0F':'\\uD83D\\uDCF7';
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
          var show=(group==='__all__')||!cg||(cg===group);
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
        // Show "ready to shoot" overlay with live camera background
        var startOv=document.createElement('div');
        startOv.style.cssText='position:fixed;inset:0;z-index:2147483641;overflow:hidden;';
        // Live camera feed as background
        var camBg=document.createElement('img');
        camBg.src='/api/aquisition/stream.mjpg';
        camBg.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:cover;';
        camBg.onerror=function(){camBg.style.display='none';startOv.style.background='#000';};
        startOv.appendChild(camBg);
        // Dark vignette over camera so button is readable
        var vignette=document.createElement('div');
        vignette.style.cssText='position:absolute;inset:0;background:rgba(0,0,0,0.45);';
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
        btnStart.addEventListener('click',function(){
          startOv.remove();
          onConfirm(_opt,_type);
        });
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
        // Auto-dismiss safety: if user doesn't click within 60s, fire anyway
        var autoTimer=setTimeout(function(){if(startOv.parentNode){startOv.remove();onConfirm(_opt,_type);}},60000);
        btnStart.addEventListener('click',function(){clearTimeout(autoTimer);},true);
        btnBack.addEventListener('click',function(){clearTimeout(autoTimer);startOv.remove();_modalOpen=false;});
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
      var _cw=actionType==='collage'&&opt.canvas_width?opt.canvas_width:1920;
      var _ch=actionType==='collage'&&opt.canvas_height?opt.canvas_height:1080;
      wrap.style.cssText='position:relative;overflow:hidden;max-width:360px;width:100%;'
        +'aspect-ratio:'+_cw+'/'+_ch+';max-height:80%;';

      if(actionType==='collage'&&opt.slots&&opt.slots.length){
        var svgStr=_makeSvg(opt.slots,opt.canvas_width||1920,opt.canvas_height||1080);
        if(svgStr)wrap.innerHTML=svgStr;
      } else {
        var previewIcon=document.createElement('div');
        previewIcon.style.cssText='width:100%;aspect-ratio:4/3;background:rgba(255,255,255,0.05);'
          +'border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:64px;';
        previewIcon.textContent='\\uD83D\\uDCF7';
        wrap.appendChild(previewIcon);
      }
      if(opt.frame_url){
        var fimg=document.createElement('img');
        fimg.src=opt.frame_url;
        fimg.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;';
        fimg.onerror=function(){fimg.style.display='none';};
        wrap.style.position='relative';
        wrap.appendChild(fimg);
      }
      pv.appendChild(wrap);
    }

    // ── BUILD LEFT GRID ──────────────────────────────────────────
    sections.forEach(function(sec){
      if(!sec.opts||!sec.opts.length)return;
      var secWrap=document.createElement('div');
      secWrap.className='__pb_sec_wrap__';
      var secLabel=document.createElement('div');
      secLabel.style.cssText='color:rgba(255,255,255,0.4);font-size:10px;font-weight:700;'
        +'text-transform:uppercase;letter-spacing:1px;margin-bottom:8px;margin-top:10px;';
      secLabel.textContent=(sec.type==='image'?'\\uD83D\\uDCF7':
        '\\uD83D\\uDDBC\\uFE0F')+' '+sec.label;
      secWrap.appendChild(secLabel);

      var grid=document.createElement('div');
      grid.style.cssText='display:grid;grid-template-columns:repeat(2,1fr);gap:8px;';

      sec.opts.forEach(function(opt){
        var card=document.createElement('div');
        card.className='__pb_card__';
        card.dataset.group=(opt.group||'').trim();
        card.style.cssText='background:rgba(255,255,255,0.04);border:2px solid rgba(255,255,255,0.12);'
          +'border-radius:12px;padding:8px;cursor:pointer;transition:all 0.15s;overflow:hidden;';

        var thumb=document.createElement('div');
        var _tw=sec.type==='collage'&&opt.canvas_width?opt.canvas_width:3;
        var _th=sec.type==='collage'&&opt.canvas_height?opt.canvas_height:4;
        thumb.style.cssText='width:100%;aspect-ratio:'+_tw+'/'+_th+';border-radius:8px;background:rgba(0,0,0,0.35);'
          +'position:relative;overflow:hidden;margin-bottom:6px;max-height:160px;';

        // SVG preview for collage
        if(sec.type==='collage'&&opt.slots&&opt.slots.length){
          var svgH=_makeSvg(opt.slots,opt.canvas_width||1920,opt.canvas_height||1080);
          if(svgH)thumb.innerHTML=svgH;
        }
        if(!thumb.innerHTML){
          var tic=document.createElement('div');
          tic.style.cssText='position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:24px;';
          tic.textContent=sec.type==='collage'?'\\uD83D\\uDDBC\\uFE0F':'\\uD83D\\uDCF7';
          thumb.appendChild(tic);
        }
        if(opt.frame_url){
          var tfi=document.createElement('img');
          tfi.src=opt.frame_url;
          tfi.style.cssText='position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;';
          tfi.onerror=function(){tfi.style.display='none';};
          thumb.appendChild(tfi);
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
    if(imgOpts.length>0)sections.push({label:'Foto',type:'image',opts:imgOpts});
    if(colOpts.length>0)sections.push({label:'Kolase',type:'collage',opts:colOpts});
    _renderPickerLayout(sections,onSelect);
  }

  // Pure render function — shows collage-only modal
  function _renderCollageModal(opts,onSelect){
    _renderPickerLayout([{label:'Kolase',type:'collage',opts:opts}],onSelect);
  }

  // Show picker then fire the appropriate action
  function _showPicker(triggerType,onFire){
    var imgOpts=null,colOpts=null;
    function _tryRender(){
      if(imgOpts===null||colOpts===null)return;
      // All empty → fire immediately
      if(imgOpts.length===0&&colOpts.length===0){onFire(triggerType,0);return;}
      // Single image option, no collage → fire immediately (nothing to choose)
      if(triggerType==='image'&&imgOpts.length<=1&&colOpts.length===0){
        onFire('image',imgOpts.length?imgOpts[0].index:0);return;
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
          // When retake is pending, suppress 'finished' so Vue doesn't open item presenter
          if(window._pbRetaking){
            try{var d=JSON.parse(e.data);if(d.target==='finished')return;}catch(x){}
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

    var slotItemIds=jobmodel&&jobmodel.slot_item_ids||[];
    var isRetake=slotItemIds.length>0;

    // Reconstruct full ordered photo list.
    // For retake: interleave kept photos (from slotItemIds) with new captures (type=image).
    var newCaptures=items.filter(function(it){return it.type==='image';});
    var photoItems;
    if(isRetake){
      photoItems=[];
      var ni=0;
      slotItemIds.forEach(function(keptId){
        if(keptId){
          photoItems.push({id:keptId,type:'image',ext:'jpg'});
        }else if(ni<newCaptures.length){
          photoItems.push(newCaptures[ni++]);
        }
      });
      if(!photoItems.length)photoItems=newCaptures;
    }else{
      photoItems=newCaptures;
      if(!photoItems.length)photoItems=items.slice(0,1);
    }

    // Extract layout config
    var cfg=jobmodel&&jobmodel.configuration_set&&jobmodel.configuration_set.processing;
    var typ=jobmodel&&jobmodel.typ;
    var cw=1920,ch=1280,slots=[],frameUrl=null,bgColor=null,bgImgUrl=null;
    if(cfg){
      if(typ==='collage'){
        cw=cfg.canvas_width||1920; ch=cfg.canvas_height||1280;
        frameUrl=cfg.canvas_img_front_enable?_toUrl(cfg.canvas_img_front_file):null;
        bgColor=cfg.canvas_fill_background_enable?cfg.canvas_fill_background_color:null;
        bgImgUrl=cfg.canvas_img_background_enable?_toUrl(cfg.canvas_img_background_file):null;
        // Retake: include ALL photo slots so kept+new are shown in layout
        if(isRetake){
          slots=(cfg.merge_definition||[]).filter(function(s){return s.slot_type!=='qr';});
        }else{
          slots=(cfg.merge_definition||[]).filter(function(s){
            return!s.predefined_image&&s.slot_type!=='qr';
          });
        }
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
      window._pbRetaking=true; // tells EventSource proxy to suppress 'finished' from Vue
      var actionInfo=window._pbLastAction||{type:typ||'image',idx:0};
      if(photoItems.length>1&&typ==='collage'){
        // Partial retake: only recapture the selected slot
        var keptIds=photoItems.map(function(item,i){return i===selIdx?null:item.id;});
        fetch('/api/processing/retake-slot',{
          method:'POST',
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({action_index:actionInfo.idx,slot_index:selIdx,kept_item_ids:keptIds})
        }).catch(function(){window._pbRetaking=false;});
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
    items.forEach(function(item,i){
      var isVideo=(item.ext==='mp4'||item.ext==='webm'||item.type==='video');
      var wrap=document.createElement('div');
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
      if(d.target==='present'&&items&&items.length&&!isAutoVideo){
        // Show review overlay — backend is paused waiting for continue/abort
        _showReview(items,d.jobmodel);
      } else if((d.target==='present'||d.target==='finished')&&items&&items.length){
        // Livemode auto-job: replace loading spinner + append thumbnail
        // Only replace when spinner exists (_liveLoadingWrap!=null); user-triggered video goes to _showStrip below
        if(isAutoVideo&&_strip&&_liveLoadingWrap){
          _replaceLiveLoading(items);
        } else if(_retakeAction){
          // Full retake: fire new action. Keep _retakeAction set so
          // EventSource proxy stays blocking until counting arrives.
          var _ra=_retakeAction;
          if(window._pbFireAction)window._pbFireAction(_ra.type,_ra.idx);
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
          // New job starting — retake flow complete, Vue can navigate again
          _retakeAction=null;
          window._pbRetaking=false;
          if(_strip){_strip.remove();_strip=null;}
          // _showPrintPreview handles both first-time creation and per-slot updates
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

    _print_pay_script = (
        _make_print_payment_script(appconfig.xendit.print_price_per_copy, 1, appconfig.xendit.dev_bypass_payment)
        if appconfig.xendit.print_payment_enabled
        else ""
    )

    # Event mode — bypass all payment, serve SPA with auto-return script
    if appconfig.misc.event_mode:
        html = _SPA_INDEX.read_text(encoding="utf-8")
        event_script = _make_event_mode_script(appconfig.misc.event_mode_return_delay_seconds, appconfig.misc.event_mode_idle_timeout_seconds)
        html = html.replace("</body>", _ITEMPRESENTER_CSS + _FRAME_SELECTOR_SCRIPT + event_script + _QR_BUTTON_SCRIPT + _RESULT_THUMBS_SCRIPT + _print_pay_script + "</body>", 1)
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    # If session paywall is not active, serve SPA directly with QR button injected
    if not (appconfig.xendit.enabled and appconfig.xendit.session_payment_enabled):
        html = _SPA_INDEX.read_text(encoding="utf-8")
        html = html.replace("</body>", _ITEMPRESENTER_CSS + _FRAME_SELECTOR_SCRIPT + _QR_BUTTON_SCRIPT + _RESULT_THUMBS_SCRIPT + _print_pay_script + "</body>", 1)
        return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})

    session_token = request.cookies.get("pb_session", "")
    if session_service.is_valid(session_token):
        remaining = session_service.get_remaining_seconds(session_token)
        return _serve_spa_with_timer(remaining)

    # No valid session — show welcome page first
    return FileResponse(path=_WELCOME_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/theme")
def theme_select(request: Request):
    """Serve layout/theme selection page."""
    from ..appconfig import appconfig
    from ..services.session_service import session_service

    if appconfig.misc.event_mode or not (appconfig.xendit.enabled and appconfig.xendit.session_payment_enabled):
        return FileResponse(path=_SPA_INDEX, headers={"Cache-Control": "no-cache"})

    session_token = request.cookies.get("pb_session", "")
    if session_service.is_valid(session_token):
        # Already has a session — show theme selector
        return FileResponse(path=_THEME_INDEX, headers={"Cache-Control": "no-store"})

    # No session yet — redirect back to start
    return FileResponse(path=_WELCOME_INDEX, headers={"Cache-Control": "no-store"})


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
    html = html.replace("</body>", _ADMIN_LOGOUT_REDIRECT_SCRIPT + "</body>", 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-cache"})


@static_router.get("/layout-editor")
def layout_editor():
    """Serve visual layout editor — always accessible for admin use."""
    return FileResponse(path=_LAYOUT_EDITOR_INDEX, headers={"Cache-Control": "no-cache"})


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


@static_router.get("/printer-setup")
def printer_setup_page():
    """Printer setup page — configure printers and open preferences dialog."""
    return FileResponse(path=_PRINTER_SETUP_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/gallery")
def gallery_page():
    """Standalone gallery page with filter, sort, reprint and reshare."""
    return FileResponse(path=_GALLERY_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/voucher-admin")
def voucher_admin():
    """Voucher management UI — for operators to create and manage discount vouchers."""
    return FileResponse(path=_VOUCHER_ADMIN_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/camera-settings")
def camera_settings():
    """Camera backend configuration page."""
    return FileResponse(path=_CAMERA_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/processing-settings")
def processing_settings():
    """Post-processing configuration page per action."""
    return FileResponse(path=_PROCESSING_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/group-manager")
def group_manager():
    """Frame group / category management UI."""
    return FileResponse(path=_GROUP_MANAGER_INDEX, headers={"Cache-Control": "no-store"})


@static_router.get("/share-settings")
def share_settings_page():
    """Email & share button visibility configuration UI."""
    return FileResponse(path=_SHARE_SETTINGS_INDEX, headers={"Cache-Control": "no-store"})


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
    if(!confirm('Akhiri sesi sekarang?\\n\\nSesi akan berakhir dan Anda perlu membayar lagi untuk sesi baru.'))return;
    document.cookie='pb_session=;path=/;max-age=0';
    location.replace('/');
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
        document.cookie='pb_session=;path=/;max-age=0';
        location.replace('/');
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

    _print_pay_script = (
        _make_print_payment_script(appconfig.xendit.print_price_per_copy, 1, appconfig.xendit.dev_bypass_payment)
        if appconfig.xendit.print_payment_enabled
        else ""
    )
    html = html.replace("</body>", _ITEMPRESENTER_CSS + _FRAME_SELECTOR_SCRIPT + timer_script + _QR_BUTTON_SCRIPT + _RESULT_THUMBS_SCRIPT + _print_pay_script + "</body>", 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})
