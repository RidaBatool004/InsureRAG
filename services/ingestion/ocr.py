import os,time
import pymupdf,cv2,numpy as np,pytesseract
os.environ.setdefault('OMP_THREAD_LIMIT','2');cv2.setNumThreads(2)
def extract_ocr(page):
    start=time.perf_counter();dpi=int(os.getenv('OCR_DPI','300'));lang=os.getenv('OCR_LANGUAGE','eng')
    if page.rect.width*page.rect.height*(dpi/72)**2>25_000_000:raise ValueError('OCR pixel limit exceeded')
    candidates=[]
    try:
        kwargs=dict(language=lang,dpi=dpi,full=True)
        if os.getenv('TESSDATA_PREFIX'):kwargs['tessdata']=os.environ['TESSDATA_PREFIX']
        tp=page.get_textpage_ocr(**kwargs);text=page.get_text('text',textpage=tp,sort=True).strip()
        if text:candidates.append((text,'pymupdf_tesseract'))
    except Exception:pass
    if not candidates or len(candidates[0][0].split())<20:
        try:
            p=page.get_pixmap(dpi=dpi,colorspace=pymupdf.csRGB,alpha=False);g=np.frombuffer(p.samples,dtype=np.uint8).reshape(p.height,p.width,3)[:,:,1].copy();bg=cv2.GaussianBlur(g,(0,0),15);norm=cv2.divide(g,bg,scale=255);_,binary=cv2.threshold(norm,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU);text=pytesseract.image_to_string(binary,lang=lang,config=f'--oem 3 --psm 6 --dpi {dpi}',timeout=120).strip()
            if text:candidates.append((text,'background_removal_tesseract'))
        except Exception:pass
    if not candidates:raise RuntimeError('OCR failed')
    text,method=max(candidates,key=lambda x:len(x[0].split()));return dict(text=text,method=method,confidence=None,requires_review=True,word_count=len(text.split()),processing_seconds=time.perf_counter()-start)
